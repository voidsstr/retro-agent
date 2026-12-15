/*
** gstats.h - [retro3dfx STATS] per-session statistics, FX_GLIDE_STATS=<file>
**
** Clean-room lane (voodoo-cleanroom h5 Glide). For one fullscreen session -
** a successful grSstWinOpen to its grSstWinClose - Glide counts what it hands
** the card and how long it waits for it, and appends ONE line of JSON to the
** file FX_GLIDE_STATS names (gstats.c). Absent or empty: off, and nothing
** here runs.
**
** Why: Quake III "demo four" at 1024x768x32 on the V5 6000 sampled ~17% of
** the render thread inside Glide waiting on the card (FIFO full, status
** reads, the swap queue). Whether fewer command bytes per triangle, fewer
** redundant register writes or fewer texture downloads inside timed frames
** is the lever needs numbers per frame, not samples.
**
** The line holds the whole session's totals and, as "steady", the same
** metrics over the session's longest run of frames WITHOUT a texel download:
** a session also spans the menu and the level load, whose texture uploads
** fill the same command FIFO, so the whole-session per-frame averages are not
** the timed frames' (in a Quake III timedemo the longest download-free run is
** the demo itself - the uploads end before it, and the main menu drawn after
** it may upload again).
**
** OFF: the session hooks (grSstWinOpenExt's start and end, grSstWinClose,
** DLL_PROCESS_DETACH) are a call that returns at once - the end of the
** process's first successful open reads the environment - and every other
** hook site is `if (GR_STATS_GC(gc))` (grDrawTriangle's `if
** (GR_STATS_ON())`): one test of the global word _grStatsOn, hinted
** not-taken; the comparison with the counted GC is made only after it
** passed. _grStatsOn is nonzero only between a successful grSstWinOpen and its
** grSstWinClose, and only in a process whose environment had FX_GLIDE_STATS
** set at its first grSstWinOpen. Nothing the hooks guard writes a register, a
** FIFO word or Glide state. Everything is under `#if GLIDE_STATS` (the mingw
** Win32 build); elsewhere it compiles away.
**
** ON: only the GC whose open started the session is counted (_grStatsGC): a
** second board, a windowed or a surface context in the same process adds
** nothing, its FIFO wraps included.
**
** This header is Win32-free and Glide-free on purpose: retro-agent's
** tests/native/test_glide_stats.c compiles it on the Linux host (the FIFO
** byte accounting across a wrap, the per-path triangle partition, the
** per-frame texture bookkeeping, the steady run and the JSON line). The parts
** that need Windows or the GC live in gstats.c and at the hook sites. The
** formatter (GRST_IMPLEMENTATION) uses no printf: every number is converted
** here, so the line is identical on the host and in the DLL and needs no
** import.
**
** PIXELS ([retro3dfx PIXSTATS]): the card's own pixel counters - the five
** 24-bit registers grGet(GR_STATS_PIXELS_IN / _CHROMA_FAIL / _DEPTHFUNC_FAIL
** / _AFUNC_FAIL / _OUT) reads (SstRegs.stats: fbiPixelsIn, fbiChromaFail,
** fbiZfuncFail, fbiAfuncFail, fbiPixelsOut) - on EVERY chip, read when the
** session starts and at every counted swap, and nowhere else. The line's
** "pixels" block holds their totals and per-frame averages, z_fail/pixels_in
** and pixels_in per screen sample: how much of the fill the card spends on
** pixels the depth test then throws away, which is the most any culling of
** hidden geometry could save. The counters are never reset (grReset's reset
** is a nopCMD queued in the FIFO, which the card reaches only after the
** frames still queued, while a register read returns at once: read-and-reset
** would lose every count made between the two); each read adds the advance
** since the last one, modulo 2^24. FX_GLIDE_STATS_PIXELS=0 leaves the
** registers alone ("pixels":{"sampled":false,...}). Reading a register writes
** nothing either: the OFF path above is unchanged.
*/
#ifndef __GSTATS_H__
#define __GSTATS_H__

/* Compiled in for the mingw Win32 build only; elsewhere every hook site is
 * preprocessed away (the hooks need rdtsc and the Win32 glue in gstats.c). */
#ifndef GLIDE_STATS
#if defined(__GNUC__) && defined(_WIN32) && !defined(DRI_BUILD)
#define GLIDE_STATS 1
#else
#define GLIDE_STATS 0
#endif
#endif

#if defined(_MSC_VER) || defined(__WATCOMC__)
typedef unsigned __int64 grst_u64;
#else
typedef unsigned long long grst_u64;
#endif
/* A FIFO address. Glide is a 32-bit DLL, where unsigned long holds a
 * pointer; so it does on the LP64 host the test runs on. */
typedef unsigned long grst_uptr;

#if defined(__GNUC__)
#define GRST_INLINE static __inline__
#elif defined(_MSC_VER)
#define GRST_INLINE static __inline
#else
#define GRST_INLINE static
#endif

/* grDrawVertexArray modes (glide.h). gstats.c checks each against glide.h
 * at compile time, so this mirror cannot drift. */
#define GRST_MODE_POINTS                  0
#define GRST_MODE_LINE_STRIP              1
#define GRST_MODE_LINES                   2
#define GRST_MODE_POLYGON                 3
#define GRST_MODE_TRIANGLE_STRIP          4
#define GRST_MODE_TRIANGLE_FAN            5
#define GRST_MODE_TRIANGLES               6
#define GRST_MODE_TRIANGLE_STRIP_CONTINUE 7
#define GRST_MODE_TRIANGLE_FAN_CONTINUE   8

/* The [retro3dfx G3] wedge bound of the FIFO, swap and idle waits. */
#define GRST_WEDGE_POLLS 4000000UL

/* _grDrawVertexList's packet: at most 15 vertices behind one header dword */
#define GRST_VLIST_MAX_VERTS 15UL

/* [retro3dfx PIXSTATS] A chip's pixel counters, SstRegs.stats in register
 * order. What each counts is 3dfx's definition (h3regs.h; Glide's test25
 * and MesaFX's fxapi.c decompose them the same way): */
#define GRST_PIX_IN     0   /* fbiPixelsIn: pixels the triangle walker sent down the pipeline (not buffer clears) */
#define GRST_PIX_CHROMA 1   /* fbiChromaFail: pixels the chroma-key test rejected */
#define GRST_PIX_Z      2   /* fbiZfuncFail: pixels the depth test rejected - drawn, then thrown away */
#define GRST_PIX_A      3   /* fbiAfuncFail: pixels the alpha test rejected */
#define GRST_PIX_OUT    4   /* fbiPixelsOut: pixels written to a colour buffer, buffer clears and LFB writes through the pipeline included */
#define GRST_PIX_REGS   5
#define GRST_PIX_MASK   0x00FFFFFFUL  /* each register is 24 bits */
/* a Napalm board: the master and at most three slaves (gc->slaveSstRegs) */
#define GRST_PIX_CHIPS  4
/* A chip's pixel pipeline takes at most 2 pixels a clock; at <= 200 MHz a
 * 24-bit counter needs >= 41.9 ms to come round. Reads closer together than
 * this cannot have missed a wrap; reads further apart are counted in
 * GRST_PX_UNSURE ("wrap_unsure"): there a whole 2^24 may be missing. */
#define GRST_PIX_SAFE_US 40000UL
/* GrStatsState.pixMode: whether the session read the counters */
#define GRST_PIXM_NONE   0  /* not set up: the line has no "pixels" block */
#define GRST_PIXM_ON     1  /* read at the session's start and at every counted swap */
#define GRST_PIXM_OFF    2  /* FX_GLIDE_STATS_PIXELS=0: the registers were left alone */
#define GRST_PIXM_NOREGS 3  /* the GC had no 3D register mapping to read */
/* What the summed counters cover, said in the line ("scope"). */
#define GRST_PIX_SCOPE "every chip summed: a chip counts what it rasterizes " \
  "(SLI: its own bands of lines; AA: its own samples of every pixel); " \
  "by_chip[0] is the master, the only chip grGet(GR_STATS_PIXELS_*) reads"

enum {
  GRST_FRAMES = 0,      /* buffer swaps (fullscreen grBufferSwap) */

  /* Triangles, by the path that handed them to the setup code. */
  GRST_TRI_DT,          /* into grDrawTriangle, the GR_TRIANGLES array loops included */
  GRST_TRI_ARRAY,       /* GR_TRIANGLES vertex arrays; each goes through grDrawTriangle */
  GRST_TRI_STRIP,       /* GR_TRIANGLE_STRIP and _CONTINUE */
  GRST_TRI_FAN,         /* GR_TRIANGLE_FAN and _CONTINUE */
  GRST_TRI_POLY,        /* GR_POLYGON, drawn as a fan */
  GRST_TRI_AA,          /* grAADrawTriangle, antialiased GR_TRIANGLES arrays */
  GRST_TRI_LOST,        /* grDrawTriangle while the context was lost: nothing written */
  GRST_CULL_BACK,       /* discarded by Glide's own culling: backfacing */
  GRST_CULL_ZERO,       /* discarded by Glide's own culling: zero area */
  GRST_VERTS,           /* vertices written in triangle packets */
  GRST_TRI_PKTS,        /* triangle packets (packet 3) written */
  GRST_VTX_BYTES,       /* bytes of those packets, header dwords included */
  GRST_POINTS,          /* points submitted */
  GRST_LINES,           /* line segments submitted */

  /* The command FIFO. */
  GRST_FIFO_WRAPS,      /* write pointer back to the start (MakeRoom) */
  GRST_FIFO_BACKWARDS,  /* write pointer found BEHIND its mark: bytes lost - must be 0 */
  GRST_ROOM_WAITS,      /* MakeRoom found too little room and polled the read pointer */
  GRST_ROOM_SPINS,      /*   ... and the first poll was not enough: the CPU spun */
  GRST_ROOM_POLLS,      /* read-pointer polls (every chip's read pointer + status) */
  GRST_ROOM_CYC,        /* rdtsc cycles spent in that loop */
  GRST_ROOM_WEDGE,      /* [retro3dfx G3] FIFO WEDGE-BREAKs taken */

  /* grBufferSwap's swap-pending throttle (_grBufferNumPending loop). */
  GRST_SWAP_WAITS,      /* frames whose throttle spun (first answer over the limit) */
  GRST_SWAP_POLLS,      /* _grBufferNumPending calls made by the throttle */
  GRST_SWAP_CYC,        /* rdtsc cycles in the throttle */
  GRST_SWAP_WEDGE,      /* [retro3dfx G3b] swap-pending WEDGE-BREAKs taken */

  /* grFinish's idle wait (grLfbLock/grLfbUnlock call it too). */
  GRST_IDLE_WAITS,      /* fullscreen grFinish idle waits */
  GRST_IDLE_BUSY,       /* status reads in them that still said busy */
  GRST_IDLE_CYC,        /* rdtsc cycles in them */
  GRST_IDLE_WEDGE,      /* [retro3dfx G3] idle-wait bounds hit */

  /* Texture downloads: calls per entry point (a nested call counts at each
   * entry it passes: grTexDownloadMipMap calls grTexDownloadMipMapLevel per
   * level, which calls grTexDownloadMipMapLevelPartial). */
  GRST_TEX_MIPMAP,      /* grTexDownloadMipMap */
  GRST_TEX_LEVEL,       /* grTexDownloadMipMapLevel */
  GRST_TEX_PARTIAL,     /* grTexDownloadMipMapLevelPartial */
  GRST_TEX_ROWEXT,      /* grTexDownloadMipMapLevelPartialRowExt */
  GRST_TEX_TABLE,       /* grTexDownloadTable */
  GRST_TEX_TABLE_PART,  /* grTexDownloadTablePartial */
  GRST_TEX_TABLE_EXT,   /* grTexDownloadTableExt */
  GRST_TEX_TABLE_PEXT,  /* grTexDownloadTablePartialExt */
  GRST_TEX_TILED,       /* level downloads that took the tiled (surface) path: bytes not counted */
  GRST_TEX_BYTES,       /* texel bytes written (linear path), as Glide's own texBytes */
  GRST_TABLE_LOADS,     /* palette and NCC table loads, from any entry point */
  GRST_TABLE_BYTES,     /* their bytes */
  GRST_TEX_FRAMES,      /* frames in which a texel download happened */

  GRST_VALIDATE,        /* _grValidateState calls */
  GRST_VALIDATE_REGS,   /* registers in its fbzColorPath..chromaRange state packet */
  GRST_STATUS,          /* _grSstStatus calls (each reads every chip's status register) */
  GRST_LFB_LOCKS,       /* grLfbLock calls */

  /* [retro3dfx PIXSTATS] the pixel counters: every read chip's advance,
   * summed - GRST_PX_IN + GRST_PIX_xxx - and the reads themselves. */
  GRST_PX_IN,           /* fbiPixelsIn */
  GRST_PX_CHROMA,       /* fbiChromaFail */
  GRST_PX_Z,            /* fbiZfuncFail */
  GRST_PX_A,            /* fbiAfuncFail */
  GRST_PX_OUT,          /* fbiPixelsOut */
  GRST_PX_READS,        /* counted swaps that read them */
  GRST_PX_UNSURE,       /* of those, read over GRST_PIX_SAFE_US after the one before */
  GRST_PX_RESETS,       /* grReset(GR_STATS_PIXELS) calls by the app: each spoils the interval its reset lands in */

  GRST_N
};

/* GRST_PX_IN + GRST_PIX_xxx is that register's counter */
typedef char grst_px_order_pin[(GRST_PX_CHROMA - GRST_PX_IN == GRST_PIX_CHROMA &&
                                GRST_PX_Z - GRST_PX_IN == GRST_PIX_Z &&
                                GRST_PX_A - GRST_PX_IN == GRST_PIX_A &&
                                GRST_PX_OUT - GRST_PX_IN == GRST_PIX_OUT &&
                                GRST_PIX_OUT + 1 == GRST_PIX_REGS) ? 1 : -1];

/* The counters at a frame boundary (the end of a grBufferSwap). */
typedef struct {
  grst_u64  frame;           /* frames completed (c[GRST_FRAMES]) */
  grst_u64  fifo;            /* command FIFO bytes written by then */
  grst_u64  tsc;             /* rdtsc then; 0 without a TSC */
  grst_u64  c[GRST_N];
} grst_snap;

typedef struct {
  grst_u64  c[GRST_N];

  /* Command FIFO bytes = fifoBanked + (write pointer - fifoMark). */
  grst_u64  fifoBanked;      /* what the pointer advanced in passes ended by a wrap */
  grst_uptr fifoMark;        /* where the current pass started */

  /* Texel downloads of the frame in progress. */
  grst_u64  frameTexOps;
  grst_u64  frameTexBytes;
  grst_u64  texLastFrame;    /* 1-based frame of the last texel download, 0 = none */
  grst_u64  texMaxFrameBytes;

  /* The steady run: the longest run of whole frames with no texel download.
   * runStart: the end of the last frame that had one (or the session start);
   * last: the end of the last frame; bestStart..bestEnd: the longest run
   * closed so far (none while bestEnd.frame == bestStart.frame). */
  grst_snap runStart, last, bestStart, bestEnd;

  /* Scratch of the wait hooks (MakeRoom, grBufferSwap, grFinish): their
   * rdtsc at entry, and MakeRoom's gc->stats.fifoStalls at entry. Written
   * only by a hook that is counting, so the off path keeps no live local. */
  grst_u64  roomT0, swapT0, idleT0;
  unsigned long roomStalls0;

  int       tscOk;           /* rdtsc may be executed (CPUID's TSC bit, seen at open) */

  /* [retro3dfx PIXSTATS] the pixel counters (grst_pix_*). */
  int           pixMode;                                 /* GRST_PIXM_* */
  unsigned int  pixChips;                                /* chips read; 0 unless pixMode is ON */
  unsigned long pixLast[GRST_PIX_CHIPS][GRST_PIX_REGS];  /* each register as last read, 24 bits */
  grst_u64      pixChip[GRST_PIX_CHIPS][GRST_PIX_REGS];  /* each chip's advance, the session's */
  grst_u64      pixLastTsc;                              /* rdtsc at the last read; 0 = none */
  grst_u64      pixSafeCyc;                              /* GRST_PIX_SAFE_US in rdtsc cycles; 0 = unknown */
} GrStatsState;

/* rdtsc. Executed only when tscOk says the CPU has one. */
#if defined(__GNUC__) && (defined(__i386__) || defined(__x86_64__))
GRST_INLINE grst_u64
grst_rdtsc(void)
{
  unsigned int lo, hi;
  __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
  return ((grst_u64) hi << 32) | lo;
}
#else
GRST_INLINE grst_u64
grst_rdtsc(void)
{
  return 0;
}
#endif

/* --------------------------------------------------------------------------
 * Command FIFO byte accounting.
 *
 * Nothing is added per FIFO write: the session marks the write pointer at
 * open, MakeRoom banks the distance it advanced each time it wraps it back to
 * fifoStart, and the end adds the last pass. The total is therefore exact
 * however many times the 1 MB ring wrapped.
 * -------------------------------------------------------------------------- */
GRST_INLINE void
grst_fifo_start(GrStatsState *s, grst_uptr ptr)
{
  s->fifoBanked = 0;
  s->fifoMark = ptr;
}

/* Bytes from mark to cur in one pass. A pointer BEHIND its mark breaks the
 * accounting's one assumption; it is counted (GRST_FIFO_BACKWARDS, reported)
 * and adds nothing, never an unsigned wrap of ~4 GB. */
GRST_INLINE grst_u64
grst_fifo_span(GrStatsState *s, grst_uptr mark, grst_uptr cur)
{
  if (cur >= mark)
    return (grst_u64) (cur - mark);
  s->c[GRST_FIFO_BACKWARDS]++;
  return 0;
}

/* MakeRoom is about to set the write pointer back to fifoStart. ptr is the
 * pointer after the jump packet was written; unadvanced = jump bytes written
 * WITHOUT advancing it (the autoBump branch stores its one dword at fifoPtr). */
GRST_INLINE void
grst_fifo_wrap(GrStatsState *s, grst_uptr ptr, unsigned long unadvanced,
               grst_uptr start)
{
  s->fifoBanked += grst_fifo_span(s, s->fifoMark, ptr) + unadvanced;
  s->fifoMark = start;
  s->c[GRST_FIFO_WRAPS]++;
}

/* Bytes written since grst_fifo_start, the write pointer now at cur. */
GRST_INLINE grst_u64
grst_fifo_total(GrStatsState *s, grst_uptr cur)
{
  return s->fifoBanked + grst_fifo_span(s, s->fifoMark, cur);
}

/* The same, for a frame-boundary snapshot: no side effect (a pointer behind
 * its mark is counted once, by the session's grst_fifo_total at the end). */
GRST_INLINE grst_u64
grst_fifo_peek(const GrStatsState *s, grst_uptr cur)
{
  return s->fifoBanked + ((cur >= s->fifoMark) ? (grst_u64) (cur - s->fifoMark) : 0);
}

/* --------------------------------------------------------------------------
 * Triangles.
 * -------------------------------------------------------------------------- */

/* Whether grDrawTriangle's setup proc will find the context lost and write
 * nothing: Glide already knows it (contextP false - grSelectContext then
 * installs the null procs) or lostFlag, the test the proc itself makes at its
 * start (GR_BEGIN_NOFIFOCHECK_RET under GLIDE_ALT_TAB: a fullscreen GC whose
 * *lostContext is set - contextP is refreshed only by MakeRoom and
 * grSelectContext, neither of which runs while nothing can be written, so it
 * stays true through an alt-tab). The caller reads both BEFORE the call, as
 * the proc does. */
GRST_INLINE int
grst_context_lost(int contextP, int lostFlag)
{
  return !contextP || lostFlag;
}

/* grDrawTriangle's call of the setup proc returned r: 1 sent (3 vertices in
 * one packet), 0 zero area, -1 backfacing (gxdraw.c internal_trisetup /
 * _grTriCull; the clip-space proc always sends). lost (grst_context_lost):
 * the proc wrote nothing and answered 0 - that is not a cull. vsize: bytes a
 * vertex takes in the packet (gc->state.vData.vSize). */
GRST_INLINE void
grst_tri_result(GrStatsState *s, long r, int lost, unsigned long vsize)
{
  s->c[GRST_TRI_DT]++;
  if (lost) {
    s->c[GRST_TRI_LOST]++;
    return;
  }
  if (r > 0) {
    s->c[GRST_VERTS] += 3;
    s->c[GRST_TRI_PKTS]++;
    s->c[GRST_VTX_BYTES] += 4 + 3 * (grst_u64) vsize;
  } else if (r == 0) {
    s->c[GRST_CULL_ZERO]++;
  } else {
    s->c[GRST_CULL_BACK]++;
  }
}

/* n vertices through _grDrawVertexList: packets of at most 15 behind one
 * header dword each. */
GRST_INLINE void
grst_vlist(GrStatsState *s, unsigned long n, unsigned long vsize)
{
  const unsigned long pkts = n / GRST_VLIST_MAX_VERTS + ((n % GRST_VLIST_MAX_VERTS) != 0);

  s->c[GRST_VERTS] += n;
  s->c[GRST_TRI_PKTS] += pkts;
  s->c[GRST_VTX_BYTES] += (grst_u64) pkts * 4 + (grst_u64) n * vsize;
}

/* grDrawVertexArray(Contiguous)(mode, count): what its switch hands on.
 * count is the API's FxU32 as a signed value, as the code below it treats it
 * (_grDrawVertexList loops while count > 0, the GR_TRIANGLES loop while
 * (int)Count >= 3). aa: the antialiased-triangles mode is on, so GR_TRIANGLES
 * goes to _grAADrawTriangles and not through grDrawTriangle. Triangles of the
 * GR_TRIANGLES array are counted here by path only: their vertices and culls
 * are counted by grDrawTriangle, which each one passes through. */
GRST_INLINE void
grst_vertex_array(GrStatsState *s, unsigned long mode, long count,
                  unsigned long vsize, int aa)
{
  unsigned long n;

  if (count <= 0)
    return;
  n = (unsigned long) count;
  switch (mode) {
  case GRST_MODE_POINTS:
    s->c[GRST_POINTS] += n;
    break;
  case GRST_MODE_LINE_STRIP:
    s->c[GRST_LINES] += n - 1;
    break;
  case GRST_MODE_LINES:
    s->c[GRST_LINES] += n / 2;
    break;
  case GRST_MODE_POLYGON:
    if (n >= 3) s->c[GRST_TRI_POLY] += n - 2;
    grst_vlist(s, n, vsize);
    break;
  case GRST_MODE_TRIANGLE_STRIP:
    if (n >= 3) s->c[GRST_TRI_STRIP] += n - 2;
    grst_vlist(s, n, vsize);
    break;
  case GRST_MODE_TRIANGLE_FAN:
    if (n >= 3) s->c[GRST_TRI_FAN] += n - 2;
    grst_vlist(s, n, vsize);
    break;
  case GRST_MODE_TRIANGLE_STRIP_CONTINUE:
    s->c[GRST_TRI_STRIP] += n;
    grst_vlist(s, n, vsize);
    break;
  case GRST_MODE_TRIANGLE_FAN_CONTINUE:
    s->c[GRST_TRI_FAN] += n;
    grst_vlist(s, n, vsize);
    break;
  case GRST_MODE_TRIANGLES:
    if (aa)
      s->c[GRST_TRI_AA] += n / 3;
    else
      s->c[GRST_TRI_ARRAY] += n / 3;
    break;
  default:
    break;
  }
}

/* --------------------------------------------------------------------------
 * Waits.
 * -------------------------------------------------------------------------- */

/* MakeRoom's read-pointer loop polled `polls` times: its always-on
 * gc->stats.fifoStalls counts every poll but the one that ends in the
 * [retro3dfx G3] WEDGE-BREAK (that iteration breaks before the increment), so
 * the hook passes the counter's advance plus one for a wedge-break. */
GRST_INLINE unsigned long
grst_room_polls(unsigned long stallsAdvance, int wedged)
{
  return stallsAdvance + (wedged ? 1UL : 0UL);
}

/* One pass through MakeRoom's read-pointer loop: polls iterations, cycles
 * long, wedged when it ended in the [retro3dfx G3] WEDGE-BREAK. */
GRST_INLINE void
grst_room_wait(GrStatsState *s, grst_u64 cycles, unsigned long polls, int wedged)
{
  s->c[GRST_ROOM_WAITS]++;
  if (polls > 1) s->c[GRST_ROOM_SPINS]++;
  s->c[GRST_ROOM_POLLS] += polls;
  s->c[GRST_ROOM_CYC] += cycles;
  if (wedged) s->c[GRST_ROOM_WEDGE]++;
}

/* grBufferSwap's throttle: `while (_grBufferNumPending() > limit)` with
 * spins = its swapSpins. A normal exit made spins + 1 calls; the
 * WEDGE-BREAK leaves after spins calls. */
GRST_INLINE void
grst_swap_wait(GrStatsState *s, grst_u64 cycles, unsigned long spins)
{
  const int wedged = spins > GRST_WEDGE_POLLS;

  s->c[GRST_SWAP_POLLS] += wedged ? spins : (grst_u64) spins + 1;
  if (spins) s->c[GRST_SWAP_WAITS]++;
  s->c[GRST_SWAP_CYC] += cycles;
  if (wedged) s->c[GRST_SWAP_WEDGE]++;
}

/* grFinish's idle wait: busy = its busyPolls (status reads that said busy). */
GRST_INLINE void
grst_idle_wait(GrStatsState *s, grst_u64 cycles, unsigned long busy)
{
  s->c[GRST_IDLE_WAITS]++;
  s->c[GRST_IDLE_BUSY] += busy;
  s->c[GRST_IDLE_CYC] += cycles;
  if (busy > GRST_WEDGE_POLLS) s->c[GRST_IDLE_WEDGE]++;
}

/* --------------------------------------------------------------------------
 * Texture downloads, frames and the steady run.
 * -------------------------------------------------------------------------- */

/* A texel download of bytes (negative, from an inverted row range: 0). */
GRST_INLINE void
grst_texels(GrStatsState *s, long bytes)
{
  const grst_u64 b = (bytes > 0) ? (grst_u64) bytes : 0;

  s->c[GRST_TEX_BYTES] += b;
  s->frameTexOps++;
  s->frameTexBytes += b;
}

/* A palette or NCC table load of bytes. Not a texel download: it does not
 * mark the frame. */
GRST_INLINE void
grst_table(GrStatsState *s, long bytes)
{
  s->c[GRST_TABLE_LOADS]++;
  s->c[GRST_TABLE_BYTES] += (bytes > 0) ? (grst_u64) bytes : 0;
}

/* Close the texel bookkeeping of frame `frame` (1-based). */
GRST_INLINE void
grst_frame_tex_close(GrStatsState *s, grst_u64 frame)
{
  if (s->frameTexOps) {
    s->c[GRST_TEX_FRAMES]++;
    s->texLastFrame = frame;
    if (s->frameTexBytes > s->texMaxFrameBytes)
      s->texMaxFrameBytes = s->frameTexBytes;
    s->frameTexOps = 0;
    s->frameTexBytes = 0;
  }
}

/* The counters now, the write pointer at fifoPtr, rdtsc tsc. */
GRST_INLINE void
grst_snap_take(const GrStatsState *s, grst_snap *d, grst_uptr fifoPtr, grst_u64 tsc)
{
  int i;

  d->frame = s->c[GRST_FRAMES];
  d->fifo = grst_fifo_peek(s, fifoPtr);
  d->tsc = tsc;
  for (i = 0; i < GRST_N; i++)
    d->c[i] = s->c[i];
}

/* The download-free run runStart..last is over: kept if it is the longest. */
GRST_INLINE void
grst_run_close(GrStatsState *s)
{
  if (s->last.frame > s->runStart.frame &&
      s->last.frame - s->runStart.frame > s->bestEnd.frame - s->bestStart.frame) {
    s->bestStart = s->runStart;
    s->bestEnd = s->last;
  }
}

/* The session starts: the write pointer at fifoPtr, rdtsc tsc (0 without
 * one). The counters must be zero. */
GRST_INLINE void
grst_session_start(GrStatsState *s, grst_uptr fifoPtr, grst_u64 tsc)
{
  grst_fifo_start(s, fifoPtr);
  grst_snap_take(s, &s->runStart, fifoPtr, tsc);
  s->last = s->runStart;
  s->bestStart = s->runStart;
  s->bestEnd = s->runStart;
}

/* grBufferSwap: the frame in progress ends (its swap-throttle wait already
 * added), the write pointer at fifoPtr, rdtsc tsc. A frame that had a texel
 * download ends the download-free run before it and starts the next one. */
GRST_INLINE void
grst_frame_end(GrStatsState *s, grst_uptr fifoPtr, grst_u64 tsc)
{
  const int texFrame = s->frameTexOps != 0;

  s->c[GRST_FRAMES]++;
  grst_frame_tex_close(s, s->c[GRST_FRAMES]);
  if (texFrame) {
    grst_run_close(s);                  /* it ended with the frame before this */
    grst_snap_take(s, &s->runStart, fifoPtr, tsc);
    s->last = s->runStart;
  } else {
    grst_snap_take(s, &s->last, fifoPtr, tsc);
  }
}

/* The session ends: texel downloads after the last swap belong to frame
 * frames + 1, which never got its swap; the run in progress ends with the
 * last whole frame. */
GRST_INLINE void
grst_session_end(GrStatsState *s)
{
  grst_frame_tex_close(s, s->c[GRST_FRAMES] + 1);
  grst_run_close(s);
}

/* --------------------------------------------------------------------------
 * [retro3dfx PIXSTATS] The pixel counters.
 *
 * Read at the session's start (the base) and at every counted swap, after
 * the swap throttle and before the frame-end snapshot, so the steady run's
 * differences include them. Never reset: a read returns the register at once
 * while a reset (nopCMD bit 0) is a FIFO packet the card reaches only after
 * the work still queued, so read-then-reset would drop every count made
 * between the two. Each read adds the advance since the previous read. The
 * card runs behind the CPU (at most the swap-pending count of frames), so a
 * frame's read holds part of the frames before it - the per-frame averages
 * and the totals between two reads are exact, a single frame's split is not.
 * -------------------------------------------------------------------------- */

/* A register's advance from `last` to `now`, both as read: 24 bits, never
 * reset here, so a value below the last is a wrap. One wrap is seen; two are
 * not (GRST_PX_UNSURE counts the intervals long enough to hold two). */
GRST_INLINE unsigned long
grst_pix_delta(unsigned long last, unsigned long now)
{
  return ((now & GRST_PIX_MASK) - (last & GRST_PIX_MASK)) & GRST_PIX_MASK;
}

/* The session's first read: raw[chip][GRST_PIX_xxx] on `chips` chips
 * (0: none could be read - the line says so), rdtsc tsc (0 = none), safeCyc =
 * GRST_PIX_SAFE_US in rdtsc cycles (0 = unknown: "wrap_unsure" is null). */
GRST_INLINE void
grst_pix_start(GrStatsState *s, unsigned int chips,
               unsigned long raw[][GRST_PIX_REGS], grst_u64 tsc, grst_u64 safeCyc)
{
  unsigned int k, r;

  if (chips > GRST_PIX_CHIPS)
    chips = GRST_PIX_CHIPS;
  s->pixMode = chips ? GRST_PIXM_ON : GRST_PIXM_NOREGS;
  s->pixChips = chips;
  for (k = 0; k < chips; k++) {
    for (r = 0; r < GRST_PIX_REGS; r++) {
      s->pixLast[k][r] = raw[k][r] & GRST_PIX_MASK;
      s->pixChip[k][r] = 0;
    }
  }
  s->pixLastTsc = tsc;
  s->pixSafeCyc = safeCyc;
}

/* A counted swap's read: raw[chip][GRST_PIX_xxx] for the session's chips,
 * rdtsc tsc. Every register's advance goes to its chip and to the board's
 * sum; a read too long after the one before (or an rdtsc that went
 * backwards) is counted as unsure. Does nothing unless the session's first
 * read was taken. */
GRST_INLINE void
grst_pix_read(GrStatsState *s, unsigned long raw[][GRST_PIX_REGS], grst_u64 tsc)
{
  unsigned int k, r;

  if (s->pixMode != GRST_PIXM_ON)
    return;
  for (k = 0; k < s->pixChips; k++) {
    for (r = 0; r < GRST_PIX_REGS; r++) {
      const unsigned long now = raw[k][r] & GRST_PIX_MASK;
      const unsigned long d = grst_pix_delta(s->pixLast[k][r], now);

      s->pixLast[k][r] = now;
      s->pixChip[k][r] += d;
      s->c[GRST_PX_IN + r] += d;
    }
  }
  s->c[GRST_PX_READS]++;
  if (s->pixSafeCyc && tsc && s->pixLastTsc && tsc - s->pixLastTsc > s->pixSafeCyc)
    s->c[GRST_PX_UNSURE]++;
  s->pixLastTsc = tsc;
}

#ifdef GRST_IMPLEMENTATION
/* ==========================================================================
 * The environment value and the JSON line (gstats.c and the host test only).
 * ========================================================================== */

GRST_INLINE int
grst_blank(char ch)
{
  return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n';
}

/* FX_GLIDE_STATS's value as a file name: blanks around it and one pair of
 * surrounding double quotes removed - `set FX_GLIDE_STATS="C:\x.jsonl"` in a
 * batch file keeps the quotes in the value, and no file name has them.
 * Returns 1 with out set, 0 for an empty value (off), -1 when the name does
 * not fit in size bytes (out is then empty). */
GRST_INLINE int
grst_env_path(const char *e, char *out, unsigned int size)
{
  const char  *p, *q;
  unsigned int n, i;

  if (!out || size == 0)
    return -1;
  out[0] = '\0';
  if (!e)
    return 0;
  for (p = e; grst_blank(*p); p++)
    ;
  for (q = p; *q; q++)
    ;
  while (q > p && grst_blank(q[-1]))
    q--;
  if (q - p >= 2 && p[0] == '"' && q[-1] == '"') {
    p++;
    q--;
    while (p < q && grst_blank(*p))
      p++;
    while (q > p && grst_blank(q[-1]))
      q--;
  }
  n = (unsigned int) (q - p);
  if (n == 0)
    return 0;
  if (n >= size)
    return -1;
  for (i = 0; i < n; i++)
    out[i] = p[i];
  out[n] = '\0';
  return 1;
}

/* [retro3dfx PIXSTATS] FX_GLIDE_STATS_PIXELS's value: "0" (blanks around it
 * allowed) leaves the pixel counters alone - 1; unset or anything else reads
 * them - 0. */
GRST_INLINE int
grst_pix_env_off(const char *e)
{
  const char *p;

  if (!e)
    return 0;
  for (p = e; grst_blank(*p); p++)
    ;
  if (*p != '0')
    return 0;
  for (p++; grst_blank(*p); p++)
    ;
  return *p == '\0';
}

/* What the session knew besides its counters. */
typedef struct {
  const char   *end;          /* "close", "detach" or "reopen" */
  const char   *exe;          /* the process image's file name; NULL = unknown */
  const char   *trisetup;     /* "c" or "asm" */
  unsigned long pid;
  int           year, month, day, hour, minute, second; /* local time at open; year 0 = unknown */
  unsigned long width, height, bpp, aaSamples, chips, sli, buffers;
  unsigned long samplesPerChip; /* gc->grSamplesPerChip ("pixels" block only) */
  unsigned long refreshHz;    /* requested; 0 = none/unknown */
  unsigned long fifoSize;     /* command FIFO bytes */
  grst_u64      wallUs;       /* session wall clock, microseconds; 0 = unknown */
  grst_u64      tscHz;        /* rdtsc rate calibrated at open against QPC; 0 = unknown */
  grst_u64      tscHzSession; /* rdtsc delta / QPC delta over the session; 0 = unknown */
  grst_u64      fifoBytes;    /* grst_fifo_total() at the end */
} grst_report;

/* The longest line: every counter at 2^64-1 (20 digits), the exe name all
 * escapes (MAX_PATH x 6), the steady run - 9,993 bytes (pinned by
 * test_glide_stats.c with 1 KB to spare); with the [retro3dfx PIXSTATS]
 * blocks, four chips' totals included, 12,034 (test_glide_pixstats.c). */
#define GRST_LINE_MAX 16384

typedef struct {
  char        *p;
  unsigned int left;          /* room left, the terminating NUL included */
  int          overflow;
} grst_buf;

static void
grst_putc(grst_buf *b, char ch)
{
  if (b->left > 1) {
    *b->p++ = ch;
    b->left--;
    *b->p = '\0';
  } else {
    b->overflow = 1;
  }
}

static void
grst_puts(grst_buf *b, const char *s)
{
  while (*s)
    grst_putc(b, *s++);
}

static void
grst_put_u64(grst_buf *b, grst_u64 v)
{
  char t[24];
  int  i = 0;

  do {
    t[i++] = (char) ('0' + (int) (v % 10));
    v /= 10;
  } while (v);
  while (i)
    grst_putc(b, t[--i]);
}

/* v thousandths as a decimal with exactly three places: 1234 -> "1.234" */
static void
grst_put_milli(grst_buf *b, grst_u64 v)
{
  const unsigned int frac = (unsigned int) (v % 1000);

  grst_put_u64(b, v / 1000);
  grst_putc(b, '.');
  grst_putc(b, (char) ('0' + frac / 100));
  grst_putc(b, (char) ('0' + (frac / 10) % 10));
  grst_putc(b, (char) ('0' + frac % 10));
}

/* A JSON string: '"' and '\' escaped, control characters as \u00XX, bytes
 * past ASCII (an ANSI code page file name is not UTF-8) as '?'. */
static void
grst_put_jstr(grst_buf *b, const char *s)
{
  static const char hex[] = "0123456789abcdef";

  grst_putc(b, '"');
  for (; *s; s++) {
    const unsigned char ch = (unsigned char) *s;
    if (ch == '"' || ch == '\\') {
      grst_putc(b, '\\');
      grst_putc(b, (char) ch);
    } else if (ch < 0x20) {
      grst_puts(b, "\\u00");
      grst_putc(b, hex[ch >> 4]);
      grst_putc(b, hex[ch & 15]);
    } else if (ch >= 0x80) {
      grst_putc(b, '?');
    } else {
      grst_putc(b, (char) ch);
    }
  }
  grst_putc(b, '"');
}

/* round(a * m / d) for m <= 10^9 with no 64-bit overflow: quotient and
 * remainder apart, and the remainder and divisor halved together in the one
 * case (d >= ~2^34) where r * m would not fit - only the far digits move.
 * d = 0: 0. */
static grst_u64
grst_muldiv(grst_u64 a, grst_u64 m, grst_u64 d)
{
  grst_u64 q, r;

  if (d == 0)
    return 0;
  q = a / d;
  r = a % d;
  while (r != 0 && r > (~(grst_u64) 0 - (d >> 1)) / m) {
    r >>= 1;
    d >>= 1;
  }
  return q * m + (r * m + (d >> 1)) / d;
}

static void
grst_key(grst_buf *b, const char *name)
{
  grst_putc(b, ',');
  grst_put_jstr(b, name);
  grst_putc(b, ':');
}

static void
grst_field_u64(grst_buf *b, const char *name, grst_u64 v)
{
  grst_key(b, name);
  grst_put_u64(b, v);
}

static void
grst_field_str(grst_buf *b, const char *name, const char *v)
{
  grst_key(b, name);
  if (v)
    grst_put_jstr(b, v);
  else
    grst_puts(b, "null");
}

/* "name":{"total":T,"per_frame":T/frames to three places, null with no frame} */
static void
grst_metric(grst_buf *b, const char *name, grst_u64 total, grst_u64 frames)
{
  grst_key(b, name);
  grst_puts(b, "{\"total\":");
  grst_put_u64(b, total);
  grst_puts(b, ",\"per_frame\":");
  if (frames)
    grst_put_milli(b, grst_muldiv(total, 1000, frames));
  else
    grst_puts(b, "null");
  grst_putc(b, '}');
}

/* rdtsc cycles as milliseconds, three places (microsecond resolution):
 * "name":{"total":ms,"per_frame":ms}; both null without a calibrated rate. */
static void
grst_metric_ms(grst_buf *b, const char *name, grst_u64 cycles, grst_u64 hz,
               grst_u64 frames)
{
  grst_u64 us;

  grst_key(b, name);
  if (!hz) {
    grst_puts(b, "{\"total\":null,\"per_frame\":null}");
    return;
  }
  us = grst_muldiv(cycles, 1000000, hz);
  grst_puts(b, "{\"total\":");
  grst_put_milli(b, us);
  grst_puts(b, ",\"per_frame\":");
  if (frames)
    grst_put_milli(b, grst_muldiv(us, 1, frames));
  else
    grst_puts(b, "null");
  grst_putc(b, '}');
}

/* "seconds" and "fps" from a wall time in microseconds (0: unknown, null) */
static void
grst_put_clock(grst_buf *b, grst_u64 frames, grst_u64 us)
{
  grst_key(b, "seconds");
  if (us)
    grst_put_milli(b, grst_muldiv(us, 1, 1000));
  else
    grst_puts(b, "null");
  grst_key(b, "fps");
  if (us)
    grst_put_milli(b, grst_muldiv(frames, 1000000000UL, us));
  else
    grst_puts(b, "null");
}

static void
grst_put_2(grst_buf *b, int v)
{
  if (v < 0) v = 0;
  grst_putc(b, (char) ('0' + (v / 10) % 10));
  grst_putc(b, (char) ('0' + v % 10));
}

/* [retro3dfx PIXSTATS] v / 10^places with exactly `places` places (v is the
 * value times 10^places): grst_put_fixed(b, 2311, 4) -> "0.2311" */
static void
grst_put_fixed(grst_buf *b, grst_u64 v, unsigned int places)
{
  grst_u64     p = 1;
  unsigned int i;

  for (i = 0; i < places; i++)
    p *= 10;
  grst_put_u64(b, v / p);
  if (places) {
    const grst_u64 frac = v % p;

    grst_putc(b, '.');
    for (p /= 10; p; p /= 10)
      grst_putc(b, (char) ('0' + (int) ((frac / p) % 10)));
  }
}

/* the "pixels" metrics' names, in GRST_PIX_xxx order */
static const char *const grst_pix_names[GRST_PIX_REGS] = {
  "pixels_in", "chroma_fail", "z_fail", "a_fail", "pixels_out"
};

/* "pixels":{...}: c the counters (the session's, or the steady run's
 * differences), f the frames they cover. sess: the session's block, which
 * also carries the board (chips, samples per chip, screen samples, scope) and
 * each chip's totals; 0 for the steady run's. Not sampled: why. */
static void
grst_put_pixels(grst_buf *b, const grst_report *r, const GrStatsState *s,
                const grst_u64 *c, grst_u64 f, int sess)
{
  const grst_u64 ss = (grst_u64) r->width * r->height * (r->aaSamples > 1 ? r->aaSamples : 1);
  unsigned int   k;
  int            i;

  grst_key(b, "pixels");
  if (s->pixMode != GRST_PIXM_ON) {
    grst_puts(b, "{\"sampled\":false,\"why\":");
    grst_put_jstr(b, (s->pixMode == GRST_PIXM_OFF) ? "FX_GLIDE_STATS_PIXELS=0"
                                                   : "no 3D register mapping to read");
    grst_putc(b, '}');
    return;
  }
  grst_puts(b, "{\"sampled\":true");
  if (sess) {
    grst_field_u64(b, "chips", s->pixChips);
    grst_field_u64(b, "samples_per_chip", r->samplesPerChip);
    grst_field_u64(b, "screen_samples", ss);
    grst_field_str(b, "scope", GRST_PIX_SCOPE);
  }
  grst_field_u64(b, "reads", c[GRST_PX_READS]);
  grst_key(b, "wrap_unsure");
  if (s->pixSafeCyc)
    grst_put_u64(b, c[GRST_PX_UNSURE]);
  else
    grst_puts(b, "null");
  grst_field_u64(b, "app_resets", c[GRST_PX_RESETS]);
  for (i = 0; i < GRST_PIX_REGS; i++)
    grst_metric(b, grst_pix_names[i], c[GRST_PX_IN + i], f);
  /* the share of the pixels the card drew only for the depth test to reject */
  grst_key(b, "z_fail_ratio");
  if (c[GRST_PX_IN])
    grst_put_fixed(b, grst_muldiv(c[GRST_PX_Z], 10000, c[GRST_PX_IN]), 4);
  else
    grst_puts(b, "null");
  /* pixels drawn per screen sample per frame (1.000 = each sample once) */
  grst_key(b, "depth_complexity");
  if (f && ss && f <= ~(grst_u64) 0 / ss)
    grst_put_milli(b, grst_muldiv(c[GRST_PX_IN], 1000, f * ss));
  else
    grst_puts(b, "null");
  if (sess) {
    grst_key(b, "by_chip");
    grst_putc(b, '[');
    for (k = 0; k < s->pixChips; k++) {
      if (k)
        grst_putc(b, ',');
      grst_putc(b, '{');
      for (i = 0; i < GRST_PIX_REGS; i++) {
        if (i)
          grst_putc(b, ',');
        grst_put_jstr(b, grst_pix_names[i]);
        grst_putc(b, ':');
        grst_put_u64(b, s->pixChip[k][i]);
      }
      grst_putc(b, '}');
    }
    grst_putc(b, ']');
  }
  grst_putc(b, '}');
}

/* Every {"total","per_frame"} metric: c the counters (a run's: differences),
 * fifoBytes, f the frames to average over, hz the rdtsc rate. sess: the
 * session's own counters - its scalars (FIFO pointer health, wedge-breaks,
 * texture frames) go between the metrics; NULL for the steady run. */
static void
grst_put_metrics(grst_buf *b, const grst_u64 *c, grst_u64 fifoBytes, grst_u64 f,
                 grst_u64 hz, const GrStatsState *sess)
{
  /* grDrawTriangle calls that did not come from a GR_TRIANGLES array. The
   * array count can only exceed the grDrawTriangle count in a build whose
   * grDrawTriangle is not instrumented (the USE_X86 asm one). */
  const grst_u64  drawtri = (c[GRST_TRI_DT] >= c[GRST_TRI_ARRAY])
                            ? c[GRST_TRI_DT] - c[GRST_TRI_ARRAY] : 0;
  const grst_u64  other = c[GRST_TRI_POLY] + c[GRST_TRI_AA];
  const grst_u64  tris = drawtri + c[GRST_TRI_ARRAY] + c[GRST_TRI_STRIP]
                         + c[GRST_TRI_FAN] + other;

  grst_metric(b, "tris_total", tris, f);
  grst_metric(b, "tris_drawtri", drawtri, f);
  grst_metric(b, "tris_array", c[GRST_TRI_ARRAY], f);
  grst_metric(b, "tris_strip", c[GRST_TRI_STRIP], f);
  grst_metric(b, "tris_fan", c[GRST_TRI_FAN], f);
  grst_metric(b, "tris_other", other, f);
  grst_metric(b, "tris_other_polygon", c[GRST_TRI_POLY], f);
  grst_metric(b, "tris_other_aa", c[GRST_TRI_AA], f);
  grst_metric(b, "tris_culled", c[GRST_CULL_BACK] + c[GRST_CULL_ZERO], f);
  grst_metric(b, "tris_culled_backface", c[GRST_CULL_BACK], f);
  grst_metric(b, "tris_culled_zero_area", c[GRST_CULL_ZERO], f);
  grst_metric(b, "tris_lost_context", c[GRST_TRI_LOST], f);
  grst_metric(b, "verts", c[GRST_VERTS], f);
  grst_metric(b, "tri_packets", c[GRST_TRI_PKTS], f);
  grst_metric(b, "vertex_bytes", c[GRST_VTX_BYTES], f);
  grst_metric(b, "points", c[GRST_POINTS], f);
  grst_metric(b, "lines", c[GRST_LINES], f);

  grst_metric(b, "fifo_bytes", fifoBytes, f);
  grst_metric(b, "fifo_wraps", c[GRST_FIFO_WRAPS], f);
  if (sess)
    grst_field_u64(b, "fifo_ptr_backwards", c[GRST_FIFO_BACKWARDS]);
  grst_metric(b, "fifo_room_waits", c[GRST_ROOM_WAITS], f);
  grst_metric(b, "fifo_room_spins", c[GRST_ROOM_SPINS], f);
  grst_metric(b, "fifo_room_polls", c[GRST_ROOM_POLLS], f);
  grst_metric(b, "fifo_room_wait_cycles", c[GRST_ROOM_CYC], f);
  grst_metric_ms(b, "fifo_room_wait_ms", c[GRST_ROOM_CYC], hz, f);
  if (sess)
    grst_field_u64(b, "fifo_wedge_breaks", c[GRST_ROOM_WEDGE]);

  grst_metric(b, "swap_waits", c[GRST_SWAP_WAITS], f);
  grst_metric(b, "swap_polls", c[GRST_SWAP_POLLS], f);
  grst_metric(b, "swap_wait_cycles", c[GRST_SWAP_CYC], f);
  grst_metric_ms(b, "swap_wait_ms", c[GRST_SWAP_CYC], hz, f);
  if (sess)
    grst_field_u64(b, "swap_wedge_breaks", c[GRST_SWAP_WEDGE]);

  grst_metric(b, "idle_waits", c[GRST_IDLE_WAITS], f);
  grst_metric(b, "idle_busy_polls", c[GRST_IDLE_BUSY], f);
  grst_metric(b, "idle_wait_cycles", c[GRST_IDLE_CYC], f);
  grst_metric_ms(b, "idle_wait_ms", c[GRST_IDLE_CYC], hz, f);
  if (sess)
    grst_field_u64(b, "idle_wedge_breaks", c[GRST_IDLE_WEDGE]);

  grst_metric(b, "texdl_mipmap", c[GRST_TEX_MIPMAP], f);
  grst_metric(b, "texdl_level", c[GRST_TEX_LEVEL], f);
  grst_metric(b, "texdl_partial", c[GRST_TEX_PARTIAL], f);
  grst_metric(b, "texdl_rowext", c[GRST_TEX_ROWEXT], f);
  grst_metric(b, "texdl_table", c[GRST_TEX_TABLE], f);
  grst_metric(b, "texdl_table_partial", c[GRST_TEX_TABLE_PART], f);
  grst_metric(b, "texdl_table_ext", c[GRST_TEX_TABLE_EXT], f);
  grst_metric(b, "texdl_table_partial_ext", c[GRST_TEX_TABLE_PEXT], f);
  grst_metric(b, "texdl_tiled", c[GRST_TEX_TILED], f);
  grst_metric(b, "texdl_texel_bytes", c[GRST_TEX_BYTES], f);
  grst_metric(b, "texdl_table_loads", c[GRST_TABLE_LOADS], f);
  grst_metric(b, "texdl_table_bytes", c[GRST_TABLE_BYTES], f);
  if (sess) {
    grst_field_u64(b, "texdl_frames", c[GRST_TEX_FRAMES]);
    grst_field_u64(b, "texdl_last_frame", sess->texLastFrame);
    grst_field_u64(b, "texdl_max_frame_bytes", sess->texMaxFrameBytes);
  }

  grst_metric(b, "validate_state", c[GRST_VALIDATE], f);
  grst_metric(b, "validate_regs", c[GRST_VALIDATE_REGS], f);
  grst_metric(b, "status_reads", c[GRST_STATUS], f);
  grst_metric(b, "lfb_locks", c[GRST_LFB_LOCKS], f);
}

/* "steady": the longest download-free run of frames - its first and last
 * frame (1-based), its clock (rdtsc at the run's frame boundaries, null
 * without a calibrated rate) and every metric over its frames; null when no
 * whole frame went without a texel download. */
static void
grst_put_steady(grst_buf *b, const grst_report *r, const GrStatsState *s)
{
  grst_u64 d[GRST_N];
  grst_u64 n, us = 0;
  int      i;

  grst_key(b, "steady");
  if (s->bestEnd.frame <= s->bestStart.frame) {
    grst_puts(b, "null");
    return;
  }
  n = s->bestEnd.frame - s->bestStart.frame;
  for (i = 0; i < GRST_N; i++)
    d[i] = s->bestEnd.c[i] - s->bestStart.c[i];
  if (r->tscHz && s->bestEnd.tsc > s->bestStart.tsc)
    us = grst_muldiv(s->bestEnd.tsc - s->bestStart.tsc, 1000000, r->tscHz);

  grst_puts(b, "{\"first_frame\":");
  grst_put_u64(b, s->bestStart.frame + 1);
  grst_field_u64(b, "last_frame", s->bestEnd.frame);
  grst_field_u64(b, "frames", n);
  grst_put_clock(b, n, us);
  grst_put_metrics(b, d, (s->bestEnd.fifo >= s->bestStart.fifo)
                         ? s->bestEnd.fifo - s->bestStart.fifo : 0,
                   n, r->tscHz, 0);
  /* [retro3dfx PIXSTATS] the run's pixel counts: read at the swaps that end
   * its frames, so the frame-boundary snapshots hold them */
  if (s->pixMode == GRST_PIXM_ON)
    grst_put_pixels(b, r, s, d, n, 0);
  grst_putc(b, '}');
}

/* The session's one line, '\n' included, NUL-terminated. Returns its length,
 * or -1 if it did not fit in size bytes (out then holds a truncated line that
 * must not be written as JSON). */
static int
grst_format_line(char *out, unsigned int size, const grst_report *r,
                 const GrStatsState *s)
{
  grst_buf  b;
  const grst_u64  f = s->c[GRST_FRAMES];

  if (!out || size < 2)
    return -1;
  b.p = out;
  b.left = size;
  b.overflow = 0;
  out[0] = '\0';

  grst_puts(&b, "{\"glide_stats\":1");
  grst_field_str(&b, "end", r->end);
  grst_field_str(&b, "exe", r->exe);
  grst_field_u64(&b, "pid", r->pid);
  grst_key(&b, "start");
  if (r->year > 0) {
    grst_putc(&b, '"');
    grst_put_u64(&b, (grst_u64) r->year);
    grst_putc(&b, '-');
    grst_put_2(&b, r->month);
    grst_putc(&b, '-');
    grst_put_2(&b, r->day);
    grst_putc(&b, 'T');
    grst_put_2(&b, r->hour);
    grst_putc(&b, ':');
    grst_put_2(&b, r->minute);
    grst_putc(&b, ':');
    grst_put_2(&b, r->second);
    grst_putc(&b, '"');
  } else {
    grst_puts(&b, "null");
  }
  grst_field_str(&b, "trisetup", r->trisetup);

  grst_field_u64(&b, "width", r->width);
  grst_field_u64(&b, "height", r->height);
  grst_field_u64(&b, "bpp", r->bpp);
  grst_field_u64(&b, "aa_samples", r->aaSamples);
  grst_field_u64(&b, "chips", r->chips);
  grst_field_u64(&b, "sli", r->sli);
  grst_field_u64(&b, "buffers", r->buffers);
  grst_field_u64(&b, "refresh_hz", r->refreshHz);
  grst_field_u64(&b, "fifo_size", r->fifoSize);

  grst_field_u64(&b, "frames", f);
  grst_put_clock(&b, f, r->wallUs);
  grst_key(&b, "tsc");
  grst_puts(&b, s->tscOk ? "true" : "false");
  grst_field_u64(&b, "tsc_hz", r->tscHz);
  grst_field_u64(&b, "tsc_hz_session", r->tscHzSession);

  grst_put_metrics(&b, s->c, r->fifoBytes, f, r->tscHz, s);
  /* [retro3dfx PIXSTATS] only a session that set the counters up has the
   * block: without it the line is byte for byte the base STATS line */
  if (s->pixMode != GRST_PIXM_NONE)
    grst_put_pixels(&b, r, s, s->c, f, 1);
  grst_put_steady(&b, r, s);

  grst_puts(&b, "}\n");

  if (b.overflow)
    return -1;
  return (int) (b.p - out);
}
#endif /* GRST_IMPLEMENTATION */

#endif /* __GSTATS_H__ */
