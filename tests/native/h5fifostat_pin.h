/*
** h5fifostat.h - [retro3dfx FIFOSTAT] FX_GLIDE_FIFOSTAT=<file>: a trace of
** every FIFO write session in a window of frames, plus totals for every
** frame, for the clean-room lane's h5 Glide on the V5 6000.
**
** Pure C: no #include, no Win32, no Glide types. fxglide.h includes the
** types and constants; fifostat.c (the glue: environment, clock, file)
** defines H5FIFOSTAT_IMPL first and so compiles the functions; the
** retro-agent repo's tests/native/test_h5_fifostat.c compiles the same
** functions on the host.
**
** WHAT IS MEASURED. On .124 the CPU writes every command into the card's
** FIFO across PCI with write-combined stores; the bus takes about 230 MB/s
** and the CPU runs only so far ahead of it, so a long burst of FIFO writes
** stalls in the stores themselves. A SESSION is one room check and the
** packet writes it reserved room for, ending before control returns to the
** caller:
**   start - GR_CHECK_FOR_ROOM's fence test (every packet writer begins with
**           GR_CHECK_FOR_ROOM / GR_SET_EXPECTED_SIZE: REG_GROUP_BEGIN, the
**           TRI_* and DA_* packets, LINEAR_WRITE_BEGIN, the triangle list),
**           AFTER any MakeRoom call, so a MakeRoom poll is never inside a
**           session; the clock is read last;
**   end   - GR_CHECK_SIZE, which every writer ends with (REG_GROUP_END and
**           LINEAR_WRITE_END contain it; TRI_END, DA_END and the triangle
**           list's packets are followed by it); the clock is read first.
** A session's bytes are the write pointer's advance from its start to its
** end, counted across FIFO wraps (stream position = completed laps + byte
** offset of the write pointer).
**
** Odd cases, all counted per frame and never merged silently:
**   - a room check while a session is still open (a pre-reservation such as
**     GR_CHECK_FOR_ROOM(512, 0), or the texture download's alignment pad,
**     which writes one dword with no GR_CHECK_SIZE) closes the open one
**     there: recorded with H5FS_F_NOEND and dur 0 if the pointer moved
**     (its end time is not known), else counted in `empty`;
**   - a GR_CHECK_SIZE with no session open is counted in `idle_ends` (in
**     this build GR_END holds none, so these are writers' own checks);
**   - a session that ends only at its entry point's GR_END is closed by the
**     next room check as NOEND (the FIFOSTAT build's GR_END tests nothing);
**   - a session still open when its frame ends is closed there as NOEND.
**
** EVENTS. grFinish, grFlush, grSstStatus, grSstIsBusy, grLfbLock,
** grLfbUnlock, grLfbReadRegion, grLfbWriteRegion and grGet's
** GR_PENDING_BUFFERSWAPS are timed from entry to return, grBufferSwap from
** entry to the frame's end. Only TOP-LEVEL events are recorded: one inside
** another (the grSstStatus polls inside grFinish) is counted in the outer
** record's low 24 bits and in the frame's ev_nested. At most ev_cap
** top-level events of one type are recorded per frame; the rest are counted
** in the frame's totals and in ev_dropped. A MakeRoom call that polls the
** card's read pointers is one H5FS_T_MAKEROOM record, nested or not.
**
** FRAMES. Frame f runs from the return of the f-th grBufferSwap of the
** traced context (frame 0: from the trace's start) to the return of the
** next one. Every frame gets a row of totals; records are kept only for
** frames in the window [first, first + count). Rows past the frame table's
** capacity are counted in frames_lost, never written over.
**
** FILE FORMAT (little-endian; every field a u32 unless said):
**   header, H5FS_HEADER_BYTES (256):
**     0 magic "H5FIFOST" (8 bytes)       8 version (H5FS_VERSION)
**    12 header bytes (256)              16 record bytes (16)
**    20 frame-row bytes (216)           24 file-entry bytes (64)
**    28 entries in the file table       32 window first
**    36 window count                    40 records in the file
**    44 record capacity                 48 records dropped (buffer full)
**    52 frame rows in the file          56 frames seen (rows + lost)
**    60 frames lost (table full)        64 event cap (per type, per frame)
**    68 flags (H5FS_H_*)                72 TSC Hz, u64
**    80 hook cycles (one session start + end, measured at the open)
**    84 rdtsc cycles (back to back)     88 FIFO bytes
**    92 chips                           96 width   100 height
**   104 bits per pixel                 108 AA samples
**   112 the fence limit Glide uses (dwords)        116 process id
**   120 how many times this file was written       124 opens traced
**   128 build string, 64 bytes, NUL padded ("retro3dfx-094l-fifostat ...")
**   192 executable's file name, 64 bytes, NUL padded
**   file table: entries x 64 bytes - the source file of a room check site,
**     NUL padded; a session's file index i names entry i - 1 (0: unknown)
**   frame rows: rows x 216 bytes, h5fs_frame (54 u32 in declaration order);
**     with H5FS_H_PARTIAL_ROW the last row is the frame the trace ended in
**   records: records x 16 bytes, h5fs_rec:
**     t     cycles from the start of the record's frame to its start
**     dur   cycles (a NOEND session: 0)
**     a     session: bytes; event: see H5FS_T_*
**     info  type << 28 | flags << 24 | low 24 bits:
**           session: file index << 16 | source line (16 bits)
**           event:   events nested inside it (MAKEROOM: 1 = WEDGE-BREAK)
**   Records are in the order they closed; frame row r's records are
**   [rec_first, rec_first + rec_n).
*/
#ifndef H5FIFOSTAT_H
#define H5FIFOSTAT_H

typedef unsigned int       h5fs_u32;
typedef unsigned long long h5fs_u64;
typedef char h5fs_u32_is_4_bytes[(sizeof(h5fs_u32) == 4) ? 1 : -1];
typedef char h5fs_u64_is_8_bytes[(sizeof(h5fs_u64) == 8) ? 1 : -1];

#define H5FS_MAGIC          "H5FIFOST"
#define H5FS_VERSION        1u
#define H5FS_HEADER_BYTES   256u
#define H5FS_FILE_BYTES     64u
#define H5FS_MAXFILES       64u
#define H5FS_NTYPES         16u
#define H5FS_BUILD_BYTES    64u
#define H5FS_EXE_BYTES      64u

/* record types */
#define H5FS_T_SESSION      0u   /* a: bytes */
#define H5FS_T_MAKEROOM     1u   /* a: poll iterations; low 24: 1 = WEDGE-BREAK */
#define H5FS_T_SWAP         2u   /* grBufferSwap; a: cycles from its entry to its throttle's last read */
#define H5FS_T_FINISH       3u   /* grFinish */
#define H5FS_T_STATUS       4u   /* grSstStatus; a: the status it returned */
#define H5FS_T_ISBUSY       5u   /* grSstIsBusy; a: its answer */
#define H5FS_T_LFBLOCK      6u   /* grLfbLock; a: type | buffer << 8 | result << 16 */
#define H5FS_T_LFBUNLOCK    7u   /* grLfbUnlock; a: as grLfbLock */
#define H5FS_T_PENDING      8u   /* grGet(GR_PENDING_BUFFERSWAPS); a: its answer */
#define H5FS_T_FLUSH        9u   /* grFlush */
#define H5FS_T_OPEN         10u  /* grSstWinOpen returned (dur 0) */
#define H5FS_T_CLOSE        11u  /* grSstWinClose began (dur 0) */
#define H5FS_T_LFBREAD      12u  /* grLfbReadRegion; a: buffer | result << 16 */
#define H5FS_T_LFBWRITE     13u  /* grLfbWriteRegion; a: buffer | result << 16 */

/* record flags (4 bits) */
#define H5FS_F_NOEND        0x1u /* session closed by the next room check or its frame's end: dur 0 */
#define H5FS_F_MAKEROOM     0x2u /* session: MakeRoom ran in its room check */
#define H5FS_F_FENCE        0x4u /* session: its room check made Glide's 64K-write P6 fence */
#define H5FS_F_NESTED       0x8u /* MAKEROOM: inside an event */

/* frame row marks */
#define H5FS_M_OPEN         0x01u /* a traced grSstWinOpen returned in this frame */
#define H5FS_M_CLOSE        0x02u /* a traced grSstWinClose began in this frame */
#define H5FS_M_PARTIAL      0x04u /* the trace ended inside this frame (no swap ended it) */
#define H5FS_M_WINDOW       0x08u /* the frame is in the record window */
#define H5FS_M_WRITE        0x10u /* the file was written during this frame (its time is in it) */

/* header flags */
#define H5FS_H_CTRISETUP    0x01u /* C triangle setup (the asm build's triangles are not sessions) */
#define H5FS_H_WINDOW_DONE  0x02u /* every frame of the window has ended */
#define H5FS_H_AT_DETACH    0x04u /* this write: DLL_PROCESS_DETACH */
#define H5FS_H_AT_WINDOW    0x08u /* this write: the window's last frame ended */
#define H5FS_H_AT_CLOSE     0x10u /* this write: grSstWinClose */
#define H5FS_H_PARTIAL_ROW  0x20u /* the last frame row is H5FS_M_PARTIAL */

/* defaults and limits (fifostat.c reads the environment) */
#define H5FS_DEF_FIRST      100u
#define H5FS_DEF_COUNT      100u
#define H5FS_DEF_RECORDS    524288u
#define H5FS_MIN_RECORDS    1024u
#define H5FS_MAX_RECORDS    8388608u
#define H5FS_DEF_FRAMES     16384u
#define H5FS_MIN_FRAMES     16u
#define H5FS_MAX_FRAMES     1048576u
#define H5FS_DEF_EVCAP      256u
#define H5FS_MAX_EVCAP      65536u

typedef struct {
  h5fs_u32 t, dur, a, info;
} h5fs_rec;

typedef struct {
  h5fs_u32 t0_lo, t0_hi;      /* TSC at the frame's start */
  h5fs_u32 cycles;            /* to the return of the swap that ended it */
  h5fs_u32 sessions;          /* sessions that wrote bytes (NOEND included) */
  h5fs_u32 bytes;             /* their bytes */
  h5fs_u32 sess_cycles;       /* their durations (NOEND: 0) */
  h5fs_u32 fifo_bytes;        /* the write pointer's advance over the frame, wraps included */
  h5fs_u32 noend;             /* sessions closed without an end */
  h5fs_u32 empty;             /* room checks closed with nothing written */
  h5fs_u32 idle_ends;         /* GR_CHECK_SIZEs with no session open */
  h5fs_u32 mr_calls;          /* MakeRoom calls */
  h5fs_u32 mr_waits;          /* of them, calls that polled the card */
  h5fs_u32 mr_wait_cycles;    /* cycles in the poll loops */
  h5fs_u32 mr_polls;          /* poll iterations */
  h5fs_u32 fences;            /* Glide's 64K-write P6 fences made at room checks */
  h5fs_u32 wraps;             /* FIFO laps completed */
  h5fs_u32 rec_first;         /* index of the frame's first record */
  h5fs_u32 rec_n;             /* records kept for the frame */
  h5fs_u32 rec_dropped;       /* records lost to a full buffer */
  h5fs_u32 ev_dropped;        /* top-level events over the per-type cap: counted, not recorded */
  h5fs_u32 ev_nested;         /* events that began inside another event */
  h5fs_u32 marks;             /* H5FS_M_* */
  h5fs_u32 ev_n[H5FS_NTYPES]; /* top-level events by type (H5FS_T_SESSION's slot stays 0) */
  h5fs_u32 ev_cycles[H5FS_NTYPES];
} h5fs_frame;

typedef char h5fs_rec_is_16_bytes[(sizeof(h5fs_rec) == 16) ? 1 : -1];
typedef char h5fs_frame_is_216_bytes[(sizeof(h5fs_frame) == 216) ? 1 : -1];
#define H5FS_REC_BYTES      16u
#define H5FS_FRAME_BYTES    216u

typedef struct {
  /* the window and the buffers (h5fs_init) */
  h5fs_u32 first, count;
  h5fs_rec *rec;
  h5fs_u32 rec_cap, rec_n, rec_dropped;
  h5fs_frame *frm;
  h5fs_u32 frm_cap, frm_n, frames_lost;
  h5fs_u32 ev_cap;
  /* the current frame */
  h5fs_u32 frame;             /* frames ended so far = this frame's index */
  h5fs_u32 in_window;
  h5fs_u32 window_done;
  h5fs_u64 frame_t0;
  h5fs_u64 frame_pos0;
  h5fs_frame cur;
  h5fs_u32 ev_seen[H5FS_NTYPES];
  /* the open session */
  h5fs_u32 open;
  h5fs_u64 s_t0, s_pos;
  h5fs_u32 s_site, s_flags;
  /* event nesting */
  h5fs_u32 depth;
  h5fs_u32 nest;              /* events nested in the open top-level event */
  /* the FIFO stream position: bytes of every completed lap */
  h5fs_u64 lap;
  /* the source files of the room check sites */
  const char *file[H5FS_MAXFILES];
  h5fs_u32 nfiles;
  const char *last_file;
  h5fs_u32 last_idx;
} h5fs_state;

/* What the glue knows and the header carries. */
typedef struct {
  h5fs_u32 flags;             /* H5FS_H_* (the AT_* bit of this write, CTRISETUP) */
  h5fs_u64 tsc_hz;
  h5fs_u32 hook_cycles, rdtsc_cycles;
  h5fs_u32 fifo_bytes, chips, width, height, bpp, aa;
  h5fs_u32 fence_limit, pid, writes, opens;
  const char *build;
  const char *exe;
} h5fs_meta;

#ifdef H5FIFOSTAT_IMPL

/* ------------------------------------------------------------------------
** Parsing the environment
*/

/* FX_GLIDE_FIFOSTAT's path: blanks around it and one pair of surrounding
 * double quotes are removed (a batch `set X="C:\a b.bin"` keeps them).
 * 1 = a path in out; 0 = unset or empty (off); -1 = too long for out. */
static int
h5fs_env_path(const char *v, char *out, h5fs_u32 outSize)
{
  const char *b, *e;
  h5fs_u32 n, i;

  if (!out || outSize == 0)
    return -1;
  out[0] = '\0';
  if (!v)
    return 0;
  b = v;
  while (*b == ' ' || *b == '\t')
    b++;
  e = b;
  while (*e)
    e++;
  while (e > b && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\r' || e[-1] == '\n'))
    e--;
  if (e - b >= 2 && *b == '"' && e[-1] == '"') {
    b++;
    e--;
  }
  n = (h5fs_u32) (e - b);
  if (n == 0)
    return 0;
  if (n >= outSize)
    return -1;
  for (i = 0; i < n; i++)
    out[i] = b[i];
  out[n] = '\0';
  return 1;
}

/* An unsigned decimal number, blanks around it allowed. 1 = parsed into
 * *out; 0 = unset or empty; -1 = not a number, or above 4294967295. */
static int
h5fs_env_u32(const char *v, h5fs_u32 *out)
{
  h5fs_u64 x = 0;
  int digits = 0;

  if (!v)
    return 0;
  while (*v == ' ' || *v == '\t')
    v++;
  if (!*v)
    return 0;
  while (*v >= '0' && *v <= '9') {
    x = x * 10u + (h5fs_u32) (*v - '0');
    if (x > 0xFFFFFFFFull)
      return -1;
    v++;
    digits++;
  }
  while (*v == ' ' || *v == '\t' || *v == '\r' || *v == '\n')
    v++;
  if (!digits || *v)
    return -1;
  *out = (h5fs_u32) x;
  return 1;
}

/* FX_GLIDE_FIFOSTAT_FRAMES: "<first>,<count>", "<first>:<count>", or
 * "<first>" alone (count H5FS_DEF_COUNT). 1 = parsed; 0 = unset or empty
 * (the defaults); -1 = malformed (the defaults; the glue says so). A count
 * of 0 keeps no records, only the frame rows. */
static int
h5fs_parse_window(const char *v, h5fs_u32 *first, h5fs_u32 *count)
{
  char a[24], b[24];
  h5fs_u32 na = 0, nb = 0, f = 0, c = H5FS_DEF_COUNT;
  int second = 0, ra;

  *first = H5FS_DEF_FIRST;
  *count = H5FS_DEF_COUNT;
  if (!v)
    return 0;
  for (; *v; v++) {
    if (*v == ',' || *v == ':') {
      if (second)
        return -1;
      second = 1;
      continue;
    }
    if (!second) {
      if (na + 1 >= sizeof(a))
        return -1;
      a[na++] = *v;
    } else {
      if (nb + 1 >= sizeof(b))
        return -1;
      b[nb++] = *v;
    }
  }
  a[na] = '\0';
  b[nb] = '\0';
  ra = h5fs_env_u32(a, &f);
  if (ra == 0 && !second)
    return 0;
  if (ra != 1)
    return -1;
  if (second && h5fs_env_u32(b, &c) != 1)
    return -1;
  if (c > 0xFFFFFFFFu - f)
    return -1;
  *first = f;
  *count = c;
  return 1;
}

/* A number from the environment, clamped to [lo, hi]; def when unset or
 * malformed (*bad set when malformed). */
static h5fs_u32
h5fs_env_clamped(const char *v, h5fs_u32 def, h5fs_u32 lo, h5fs_u32 hi, int *bad)
{
  h5fs_u32 x = 0;
  const int r = h5fs_env_u32(v, &x);

  if (r < 0 && bad)
    *bad = 1;
  if (r != 1)
    return def;
  if (x < lo)
    return lo;
  if (x > hi)
    return hi;
  return x;
}

/* ------------------------------------------------------------------------
** The state
*/

static void
h5fs_zero(void *p, h5fs_u32 n)
{
  unsigned char *b = (unsigned char *) p;
  while (n--)
    *b++ = 0;
}

static h5fs_u32
h5fs_window_has(const h5fs_state *s, h5fs_u32 frame)
{
  return (frame >= s->first) && (frame - s->first < s->count);
}

static h5fs_u32
h5fs_sat32(h5fs_u64 v)
{
  return (v > 0xFFFFFFFFull) ? 0xFFFFFFFFu : (h5fs_u32) v;
}

static void
h5fs_frame_begin(h5fs_state *s, h5fs_u64 t0, h5fs_u64 pos0)
{
  h5fs_zero(&s->cur, sizeof(s->cur));
  h5fs_zero(s->ev_seen, sizeof(s->ev_seen));
  s->frame_t0 = t0;
  s->frame_pos0 = pos0;
  s->cur.t0_lo = (h5fs_u32) t0;
  s->cur.t0_hi = (h5fs_u32) (t0 >> 32);
  s->cur.rec_first = s->rec_n;
  s->in_window = h5fs_window_has(s, s->frame);
  if (s->in_window)
    s->cur.marks |= H5FS_M_WINDOW;
}

/* The buffers are the caller's: rec_cap records, frm_cap frame rows (either
 * may be NULL with cap 0). The trace starts at t0 with the FIFO stream at
 * position pos0 (the write pointer's byte offset), in frame 0. */
static void
h5fs_init(h5fs_state *s, h5fs_rec *rec, h5fs_u32 rec_cap, h5fs_frame *frm, h5fs_u32 frm_cap,
          h5fs_u32 first, h5fs_u32 count, h5fs_u32 ev_cap, h5fs_u64 t0, h5fs_u64 pos0)
{
  h5fs_zero(s, sizeof(*s));
  s->rec = rec;
  s->rec_cap = rec ? rec_cap : 0;
  s->frm = frm;
  s->frm_cap = frm ? frm_cap : 0;
  s->first = first;
  s->count = count;
  s->ev_cap = ev_cap;
  h5fs_frame_begin(s, t0, pos0);
}

/* The FIFO stream position of a write pointer at byte offset off from the
 * FIFO's start. */
static h5fs_u64
h5fs_pos(const h5fs_state *s, h5fs_u32 off)
{
  return s->lap + off;
}

/* The write pointer goes back to the FIFO's start from byte offset off (the
 * jump packet included): that lap's bytes are banked. */
static void
h5fs_wrap(h5fs_state *s, h5fs_u32 off)
{
  s->lap += off;
  s->cur.wraps++;
}

/* The trace resumes (a later grSstWinOpen) with the write pointer at byte
 * offset off, and the stream is to continue from position pos: what was
 * written while the trace was paused is not counted. */
static void
h5fs_rebase(h5fs_state *s, h5fs_u64 pos, h5fs_u32 off)
{
  s->lap = pos - off;
}

/* 1-based index of a room check's source file; 0 when the table is full or
 * the name is NULL. Compared by pointer first (one __FILE__ literal per
 * translation unit), then by text. */
static h5fs_u32
h5fs_file_index(h5fs_state *s, const char *f)
{
  h5fs_u32 i;

  if (!f)
    return 0;
  if (f == s->last_file)
    return s->last_idx;
  for (i = 0; i < s->nfiles; i++) {
    const char *x = s->file[i], *y = f;
    if (x != f) {
      while (*x && *x == *y) {
        x++;
        y++;
      }
      if (*x != *y)
        continue;
    }
    s->last_file = f;
    s->last_idx = i + 1;
    return i + 1;
  }
  if (s->nfiles >= H5FS_MAXFILES)
    return 0;
  s->file[s->nfiles++] = f;
  s->last_file = f;
  s->last_idx = s->nfiles;
  return s->nfiles;
}

static h5fs_u32
h5fs_info(h5fs_u32 type, h5fs_u32 flags, h5fs_u32 low24)
{
  return (type << 28) | ((flags & 0xFu) << 24) | (low24 & 0xFFFFFFu);
}

/* One record of the current frame, if the frame is in the window. */
static void
h5fs_put(h5fs_state *s, h5fs_u64 t0, h5fs_u64 t1, h5fs_u32 a, h5fs_u32 info)
{
  h5fs_rec *r;

  if (!s->in_window)
    return;
  if (s->rec_n >= s->rec_cap) {
    s->rec_dropped++;
    s->cur.rec_dropped++;
    return;
  }
  r = &s->rec[s->rec_n++];
  r->t = (t0 > s->frame_t0) ? h5fs_sat32(t0 - s->frame_t0) : 0;
  r->dur = (t1 > t0) ? h5fs_sat32(t1 - t0) : 0;
  r->a = a;
  r->info = info;
  s->cur.rec_n++;
}

/* Close the open session with the stream at pos; noend: no end was seen
 * (t1 is then not used). */
static void
h5fs_close(h5fs_state *s, h5fs_u64 t1, h5fs_u64 pos, int noend)
{
  h5fs_u64 bytes;
  h5fs_u32 dur, flags;

  s->open = 0;
  bytes = (pos > s->s_pos) ? pos - s->s_pos : 0;
  if (bytes == 0) {
    s->cur.empty++;
    return;
  }
  dur = noend ? 0 : ((t1 > s->s_t0) ? h5fs_sat32(t1 - s->s_t0) : 0);
  flags = s->s_flags | (noend ? H5FS_F_NOEND : 0);
  s->cur.sessions++;
  s->cur.bytes += h5fs_sat32(bytes);
  s->cur.sess_cycles += dur;
  if (noend)
    s->cur.noend++;
  h5fs_put(s, s->s_t0, s->s_t0 + dur, h5fs_sat32(bytes),
           h5fs_info(H5FS_T_SESSION, flags, s->s_site));
}

/* A room check (after its MakeRoom, if any): a session opens at stream
 * position pos; a session still open is closed as NOEND. The start time is
 * set by h5fs_session_stamp, which the glue calls last. */
static void
h5fs_session_open(h5fs_state *s, h5fs_u64 pos, h5fs_u32 file_idx, h5fs_u32 line, h5fs_u32 flags)
{
  if (s->open)
    h5fs_close(s, 0, pos, 1);
  if (flags & H5FS_F_FENCE)
    s->cur.fences++;
  s->open = 1;
  s->s_t0 = 0;
  s->s_pos = pos;
  s->s_site = ((file_idx & 0xFFu) << 16) | (line & 0xFFFFu);
  s->s_flags = flags & (H5FS_F_MAKEROOM | H5FS_F_FENCE);
}

static void
h5fs_session_stamp(h5fs_state *s, h5fs_u64 now)
{
  s->s_t0 = now;
}

/* GR_CHECK_SIZE: the open session ends at now with the stream at pos. */
static void
h5fs_session_end(h5fs_state *s, h5fs_u64 now, h5fs_u64 pos)
{
  if (!s->open) {
    s->cur.idle_ends++;
    return;
  }
  h5fs_close(s, now, pos, 0);
}

/* MakeRoom was called n times since the last look. */
static void
h5fs_makeroom_calls(h5fs_state *s, h5fs_u32 n)
{
  s->cur.mr_calls += n;
}

/* A MakeRoom call polled the card from t0 to t1, polls iterations. */
static void
h5fs_makeroom_wait(h5fs_state *s, h5fs_u64 t0, h5fs_u64 t1, h5fs_u32 polls, int wedge)
{
  const h5fs_u32 dur = (t1 > t0) ? h5fs_sat32(t1 - t0) : 0;

  s->cur.mr_waits++;
  s->cur.mr_wait_cycles += dur;
  s->cur.mr_polls += polls;
  h5fs_put(s, t0, t1, polls,
           h5fs_info(H5FS_T_MAKEROOM, s->depth ? H5FS_F_NESTED : 0, wedge ? 1u : 0u));
}

/* An event begins (the glue has read the clock). */
static void
h5fs_ev_begin(h5fs_state *s)
{
  if (s->depth == 0)
    s->nest = 0;
  else {
    s->nest++;
    s->cur.ev_nested++;
  }
  s->depth++;
}

/* An event of type `type` that began at t0 ends at t1. Only a top-level
 * event is recorded, and at most ev_cap of one type per frame. */
static void
h5fs_ev_end(h5fs_state *s, h5fs_u32 type, h5fs_u64 t0, h5fs_u64 t1, h5fs_u32 a)
{
  h5fs_u32 dur;

  if (s->depth)
    s->depth--;
  if (s->depth)
    return;
  type &= H5FS_NTYPES - 1;
  dur = (t1 > t0) ? h5fs_sat32(t1 - t0) : 0;
  s->cur.ev_n[type]++;
  s->cur.ev_cycles[type] += dur;
  if (s->ev_seen[type]++ >= s->ev_cap) {
    s->cur.ev_dropped++;
    return;
  }
  h5fs_put(s, t0, t1, a, h5fs_info(type, 0, s->nest));
}

/* A marker (grSstWinOpen returned, grSstWinClose began). */
static void
h5fs_mark(h5fs_state *s, h5fs_u32 type, h5fs_u64 now)
{
  if (type == H5FS_T_OPEN)
    s->cur.marks |= H5FS_M_OPEN;
  else if (type == H5FS_T_CLOSE)
    s->cur.marks |= H5FS_M_CLOSE;
  h5fs_put(s, now, now, 0, h5fs_info(type, 0, 0));
}

/* The current frame as a row, as it stands at now / pos: the trace ends
 * inside it (H5FS_M_PARTIAL). The state is not changed. */
static void
h5fs_partial_row(const h5fs_state *s, h5fs_u64 now, h5fs_u64 pos, h5fs_frame *row)
{
  *row = s->cur;
  row->cycles = (now > s->frame_t0) ? h5fs_sat32(now - s->frame_t0) : 0;
  row->fifo_bytes = (pos > s->frame_pos0) ? h5fs_sat32(pos - s->frame_pos0) : 0;
  row->marks |= H5FS_M_PARTIAL;
}

/* A swap returned at now (the frame ends). 1 = that was the window's last
 * frame, and the glue may write the file. */
static int
h5fs_frame_end(h5fs_state *s, h5fs_u64 now, h5fs_u64 pos)
{
  int done;

  if (s->open)
    h5fs_close(s, now, pos, 1);
  s->cur.cycles = (now > s->frame_t0) ? h5fs_sat32(now - s->frame_t0) : 0;
  s->cur.fifo_bytes = (pos > s->frame_pos0) ? h5fs_sat32(pos - s->frame_pos0) : 0;
  if (s->frm_n < s->frm_cap)
    s->frm[s->frm_n++] = s->cur;
  else
    s->frames_lost++;
  done = s->in_window && s->count && (s->frame - s->first == s->count - 1);
  if (done)
    s->window_done = 1;
  s->frame++;
  h5fs_frame_begin(s, now, pos);
  return done;
}

/* ------------------------------------------------------------------------
** Writing it out
*/

static void
h5fs_put_u32(unsigned char *p, h5fs_u32 v)
{
  p[0] = (unsigned char) v;
  p[1] = (unsigned char) (v >> 8);
  p[2] = (unsigned char) (v >> 16);
  p[3] = (unsigned char) (v >> 24);
}

static void
h5fs_put_str(unsigned char *p, h5fs_u32 n, const char *str)
{
  h5fs_u32 i = 0;

  h5fs_zero(p, n);
  if (!str)
    return;
  for (; str[i] && i + 1 < n; i++)
    p[i] = (unsigned char) str[i];
}

/* The 256-byte header. partial: a partial row follows the full ones. */
static void
h5fs_header(const h5fs_state *s, const h5fs_meta *m, int partial,
            unsigned char h[H5FS_HEADER_BYTES])
{
  const char *magic = H5FS_MAGIC;
  h5fs_u32 i, flags = m->flags;

  h5fs_zero(h, H5FS_HEADER_BYTES);
  for (i = 0; i < 8; i++)
    h[i] = (unsigned char) magic[i];
  if (s->window_done)
    flags |= H5FS_H_WINDOW_DONE;
  if (partial)
    flags |= H5FS_H_PARTIAL_ROW;
  h5fs_put_u32(h + 8, H5FS_VERSION);
  h5fs_put_u32(h + 12, H5FS_HEADER_BYTES);
  h5fs_put_u32(h + 16, H5FS_REC_BYTES);
  h5fs_put_u32(h + 20, H5FS_FRAME_BYTES);
  h5fs_put_u32(h + 24, H5FS_FILE_BYTES);
  h5fs_put_u32(h + 28, s->nfiles);
  h5fs_put_u32(h + 32, s->first);
  h5fs_put_u32(h + 36, s->count);
  h5fs_put_u32(h + 40, s->rec_n);
  h5fs_put_u32(h + 44, s->rec_cap);
  h5fs_put_u32(h + 48, s->rec_dropped);
  h5fs_put_u32(h + 52, s->frm_n + (partial ? 1u : 0u));
  h5fs_put_u32(h + 56, s->frm_n + s->frames_lost + (partial ? 1u : 0u));
  h5fs_put_u32(h + 60, s->frames_lost);
  h5fs_put_u32(h + 64, s->ev_cap);
  h5fs_put_u32(h + 68, flags);
  h5fs_put_u32(h + 72, (h5fs_u32) m->tsc_hz);
  h5fs_put_u32(h + 76, (h5fs_u32) (m->tsc_hz >> 32));
  h5fs_put_u32(h + 80, m->hook_cycles);
  h5fs_put_u32(h + 84, m->rdtsc_cycles);
  h5fs_put_u32(h + 88, m->fifo_bytes);
  h5fs_put_u32(h + 92, m->chips);
  h5fs_put_u32(h + 96, m->width);
  h5fs_put_u32(h + 100, m->height);
  h5fs_put_u32(h + 104, m->bpp);
  h5fs_put_u32(h + 108, m->aa);
  h5fs_put_u32(h + 112, m->fence_limit);
  h5fs_put_u32(h + 116, m->pid);
  h5fs_put_u32(h + 120, m->writes);
  h5fs_put_u32(h + 124, m->opens);
  h5fs_put_str(h + 128, H5FS_BUILD_BYTES, m->build);
  h5fs_put_str(h + 192, H5FS_EXE_BYTES, m->exe);
}

/* File-table entry i: the name after the last '/' or '\', NUL padded. */
static void
h5fs_file_entry(const h5fs_state *s, h5fs_u32 i, unsigned char e[H5FS_FILE_BYTES])
{
  const char *f = (i < s->nfiles) ? s->file[i] : 0, *b = f, *p;

  if (f)
    for (p = f; *p; p++)
      if (*p == '/' || *p == '\\')
        b = p + 1;
  h5fs_put_str(e, H5FS_FILE_BYTES, b);
}

/* The whole file through put(ctx, bytes, n), which returns 1 when all n
 * bytes were taken. partial: the current frame is written as a last,
 * H5FS_M_PARTIAL, row (now / pos: where the trace ends). Frame rows and
 * records go out as they sit in memory: the format is little-endian, and
 * the DLL and its host test both run little-endian. 1 = written. */
static int
h5fs_serialize(const h5fs_state *s, const h5fs_meta *m, int partial, h5fs_u64 now, h5fs_u64 pos,
               int (*put)(void *ctx, const void *p, h5fs_u32 n), void *ctx)
{
  unsigned char h[H5FS_HEADER_BYTES];
  unsigned char e[H5FS_FILE_BYTES];
  h5fs_frame row;
  h5fs_u32 i;

  h5fs_header(s, m, partial, h);
  if (!put(ctx, h, H5FS_HEADER_BYTES))
    return 0;
  for (i = 0; i < s->nfiles; i++) {
    h5fs_file_entry(s, i, e);
    if (!put(ctx, e, H5FS_FILE_BYTES))
      return 0;
  }
  if (s->frm_n && !put(ctx, s->frm, s->frm_n * H5FS_FRAME_BYTES))
    return 0;
  if (partial) {
    h5fs_partial_row(s, now, pos, &row);
    if (!put(ctx, &row, H5FS_FRAME_BYTES))
      return 0;
  }
  if (s->rec_n && !put(ctx, s->rec, s->rec_n * H5FS_REC_BYTES))
    return 0;
  return 1;
}

#endif /* H5FIFOSTAT_IMPL */
#endif /* H5FIFOSTAT_H */
