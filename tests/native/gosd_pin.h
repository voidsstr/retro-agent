/*
** gosd.h - [retro3dfx OSD] the on-screen statistics overlay of our h5 Glide
** (FX_GLIDE_OSD), as pure C: no Win32, no Glide types, no hardware access.
**
** Clean-room lane (voodoo-cleanroom h5 Glide, fork branch retro3dfx-osd, from
** 104fa84). gosd.c is the DLL glue (environment, timer, hotkey, the FIFO
** writes); every decision it makes is a function here, and the retro-agent
** native test tests/native/test_h5_glide_osd.c includes THIS file - the true
** source when its checkout's fork clone carries it, else the byte-identical
** pin tests/native/gosd_pin.h - so the test runs the code the DLL runs.
**
** HOW IT DRAWS (and why not through the LFB): at grBufferSwap, after the
** game's last draw and before the swap command, gosd.c queues a translucent
** panel and the text as flat-shaded rectangles - each one a two-triangle fan
** in its own packet-3, x/y only - through the command FIFO, inside a
** save/restore of exactly the registers it changes (the pattern of 3dfx's own
** _grTriFill, gglide.c). The game's software state (gc->state) is never
** written. That is the cheaper and the safer of the two ways the task offered:
**   - an LFB write must be ordered against the FIFO, so every frame would pay
**     a grFinish (the CPU waits for the card to finish the frame - _grLfbLock's
**     idle lock, which is what 3dfx's _grShamelessPlug pays); triangles are
**     ordered with the game's own triangles for free;
**   - triangles reach every chip of an SLI board the way the game's do (each
**     chip rasterises its own bands); an LFB write relies on the kernel's SLI
**     LFB snoop setup;
**   - no texture memory is needed (a Glide application owns all of it).
** Under anti-aliasing the overlay stays OFF (section 2): fogMode is written
** per chip there (distate.c, the dither rotation), and nothing here has been
** proven on a multi-chip AA board.
**
** Sections: 1 switches, 2 gates, 3 hotkey, 4 frame statistics, 5 text,
** 6 font, 7 glyph rectangles, 8 layout, 9 the rectangle list, 10 register
** values, 11 colours.
*/
#ifndef GOSD_H
#define GOSD_H

typedef unsigned int       gosd_u32;    /* 32 bits on ILP32 (the DLL) and LP64 (the tests) */
typedef unsigned long long gosd_u64;

/* ==== 1. switches ===========================================================
 * FX_GLIDE_OSD       absent, "", 0, off: OFF (the default) - every hook is one
 *                    test of _grOsdMode
 *                    fps, 1:  the frame rate
 *                    full, 2: frame rate, frame time (average and longest),
 *                             triangles and texture downloads per frame, the
 *                             chips/SLI/AA configuration, the mode
 *                    anything else: OFF, and said so (known = 0)
 * FX_GLIDE_OSD_KEY   a Windows virtual-key code, decimal or 0x-hex, 1..254,
 *                    that shows/hides the overlay (polled once per swap).
 *                    absent, "", 0: no key. Anything else: no key (known = 0).
 * FX_GLIDE_OSD_POS   tl (default), tr, bl, br: the screen corner.
 * Values are matched without case and around surrounding blanks. */
#define GOSD_OFF   0
#define GOSD_FPS   1
#define GOSD_FULL  2

#define GOSD_POS_TL 0
#define GOSD_POS_TR 1
#define GOSD_POS_BL 2
#define GOSD_POS_BR 3

static __inline int
gosd_lower(int c)
{
  return (c >= 'A' && c <= 'Z') ? c - 'A' + 'a' : c;
}

static __inline int
gosd_blank(int c)
{
  return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

/* s equals the lower-case literal w, ignoring case and surrounding blanks */
static __inline int
gosd_word(const char *s, const char *w)
{
  const char *e;

  while (gosd_blank(*s))
    s++;
  for (e = s; *e; e++)
    ;
  while (e > s && gosd_blank(e[-1]))
    e--;
  while (s < e && *w && gosd_lower(*s) == *w) {
    s++;
    w++;
  }
  return s == e && *w == 0;
}

/* "" (or only blanks) */
static __inline int
gosd_empty(const char *s)
{
  while (gosd_blank(*s))
    s++;
  return *s == 0;
}

static __inline int
gosd_parse_mode(const char *s, int *known)
{
  *known = 1;
  if (s == 0 || gosd_empty(s) || gosd_word(s, "0") || gosd_word(s, "off"))
    return GOSD_OFF;
  if (gosd_word(s, "fps") || gosd_word(s, "1"))
    return GOSD_FPS;
  if (gosd_word(s, "full") || gosd_word(s, "2"))
    return GOSD_FULL;
  *known = 0;
  return GOSD_OFF;
}

/* 0 = no key */
static __inline unsigned
gosd_parse_key(const char *s, int *known)
{
  unsigned long v = 0;
  int base = 10, digits = 0;

  *known = 1;
  if (s == 0 || gosd_empty(s))
    return 0;
  while (gosd_blank(*s))
    s++;
  if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
    base = 16;
    s += 2;
  }
  for (; *s && !gosd_blank(*s); s++) {
    int d;
    if (*s >= '0' && *s <= '9')
      d = *s - '0';
    else if (base == 16 && gosd_lower(*s) >= 'a' && gosd_lower(*s) <= 'f')
      d = gosd_lower(*s) - 'a' + 10;
    else
      break;
    v = v * base + d;
    digits++;
    if (v > 0xffff)
      break;
  }
  while (gosd_blank(*s))
    s++;
  if (*s || digits == 0 || v > 254) {
    *known = 0;
    return 0;
  }
  return (unsigned) v;          /* 0 is "no key", and known */
}

static __inline int
gosd_parse_pos(const char *s, int *known)
{
  *known = 1;
  if (s == 0 || gosd_empty(s) || gosd_word(s, "tl"))
    return GOSD_POS_TL;
  if (gosd_word(s, "tr"))
    return GOSD_POS_TR;
  if (gosd_word(s, "bl"))
    return GOSD_POS_BL;
  if (gosd_word(s, "br"))
    return GOSD_POS_BR;
  *known = 0;
  return GOSD_POS_TL;
}

/* ==== 2. gates ==============================================================
 * Per session (decided once at grSstWinOpenExt): drawn, or refused for the
 * whole session with a reason the log names. Any anti-aliasing (more than one
 * sample, on any number of chips) is refused: under AA Glide writes fogMode
 * per chip (distate.c, the dither rotation) and the overlay would broadcast
 * it; an LFB READ froze the V5 6000 under AA, and nothing of this path was
 * proven there. Windowed Glide never reaches the hook (grBufferSwap returns
 * before it), so it is named here only to be logged. */
#define GOSD_SESSION_DRAW      0
#define GOSD_SESSION_AA        1
#define GOSD_SESSION_WINDOWED  2

static __inline int
gosd_session(unsigned long pixelSample, int windowed)
{
  if (windowed)
    return GOSD_SESSION_WINDOWED;
  if (pixelSample > 1)
    return GOSD_SESSION_AA;
  return GOSD_SESSION_DRAW;
}

static __inline const char *
gosd_session_name(int why)
{
  switch (why) {
  case GOSD_SESSION_DRAW:     return "drawn";
  case GOSD_SESSION_AA:       return "REFUSED - anti-aliasing: the overlay stays off under AA (unproven there)";
  case GOSD_SESSION_WINDOWED: return "REFUSED - windowed Glide (the overlay draws in fullscreen only)";
  }
  return "REFUSED - unknown";
}

/* Per frame, in a session that is drawn. The first check that holds is the
 * reason counted: hidden, then texbuf, front, lfb, masked (texbuf before
 * front: tbext - grRenderBuffer(GR_BUFFER_TEXTUREBUFFER_EXT), grTextureBuffer -
 * sets gc->curBuffer = 0xffffffff, so a texture-buffer frame never has
 * toBackBuffer and was counted "front"; 094g final review, 2026-12-16). The
 * numbers keep the totals line's order. */
#define GOSD_FRAME_DRAW     0
#define GOSD_FRAME_HIDDEN   1   /* hidden with the hotkey */
#define GOSD_FRAME_FRONT    2   /* the frame's colour buffer is not the back buffer:
                                 * the front buffer, or none chosen since a tbext
                                 * switch (no draw has validated one yet) */
#define GOSD_FRAME_TEXBUF   3   /* the game renders into a texture (tbext) */
#define GOSD_FRAME_LFB      4   /* an LFB lock is held across the swap */
#define GOSD_FRAME_MASKED   5   /* colour writes are masked (grColorMaskExt) */
#define GOSD_FRAME_NREASONS 6

/* renderMode's RGB write masks (h3defs.h SST_RM_*_WMASK, pinned by gosd.c) */
#define GOSD_RM_RGB_WMASK   ((1u << 17) | (1u << 18) | (1u << 19))

static __inline int
gosd_frame(int visible, int toBackBuffer, int textureBufferOn,
           gosd_u32 lfbLocks, int napalm, gosd_u32 renderMode)
{
  if (!visible)
    return GOSD_FRAME_HIDDEN;
  if (textureBufferOn)
    return GOSD_FRAME_TEXBUF;
  if (!toBackBuffer)
    return GOSD_FRAME_FRONT;
  if (lfbLocks)
    return GOSD_FRAME_LFB;
  if (napalm && (renderMode & GOSD_RM_RGB_WMASK) != GOSD_RM_RGB_WMASK)
    return GOSD_FRAME_MASKED;
  return GOSD_FRAME_DRAW;
}

static __inline const char *
gosd_frame_name(int why)
{
  static const char *const n[GOSD_FRAME_NREASONS] = {
    "drawn", "hidden", "front", "texbuf", "lfb", "masked"
  };
  return (why >= 0 && why < GOSD_FRAME_NREASONS) ? n[why] : "?";
}

/* ==== 3. hotkey =============================================================
 * GetAsyncKeyState, polled once per swap, both of its bits: the high bit is
 * "down now", the low bit "pressed since the last read" - set by a key-down
 * event (taken here to include autorepeat ones: the rule below is right
 * either way) and cleared by ANY caller's read of that key (Win32's own
 * caveat). One poll counts a press when
 *   - the key is down and was up at the last poll (a press seen down), or
 *   - the key is up, was up at the last poll, and was pressed in between: a
 *     press AND release that both fell between two swaps. The high bit alone
 *     never sees those - the agent's UIKEY sends the key down and up back to
 *     back, and a tap shorter than one frame (DOOM 3 runs ~10 fps on the V5)
 *     is gone by the next swap.
 * A held key (autorepeat sets the low bit at every poll) counts once, and its
 * release - up now, DOWN at the last poll, the low bit set by the last repeats
 * - does not count again. The session open primes the state with one read
 * (gosd_key_prime): that read consumes a low bit left by a press from BEFORE
 * the session, which would otherwise hide the panel at the first swap. The
 * low bit is shared: a game that reads the same key with GetAsyncKeyState
 * takes it first, and then only a press still down at a swap is seen. */
#define GOSD_KEY_DOWN  0x8000u        /* GetAsyncKeyState: down now */
#define GOSD_KEY_SINCE 0x0001u        /* GetAsyncKeyState: pressed since the last read */

/* Returns 1 when this poll sees a new press. */
static __inline int
gosd_key_press(int *wasDown, int downNow, int pressedSince)
{
  const int press = downNow ? !*wasDown : (!*wasDown && pressedSince);
  *wasDown = downNow ? 1 : 0;
  return press;
}

/* the same, from GetAsyncKeyState's value (as unsigned short) */
static __inline int
gosd_key_poll(int *wasDown, unsigned ks)
{
  return gosd_key_press(wasDown, (ks & GOSD_KEY_DOWN) != 0, (ks & GOSD_KEY_SINCE) != 0);
}

/* the session open's read: a key held now is not a press, a stale low bit is dropped */
static __inline void
gosd_key_prime(int *wasDown, unsigned ks)
{
  *wasDown = (ks & GOSD_KEY_DOWN) != 0;
}

/* ==== 4. frame statistics ===================================================
 * A window of GOSD_WINDOW_MS; at its end the averages are published (and the
 * text rebuilt), so the numbers hold still long enough to read and the text
 * work happens twice a second, not every frame. The first swap of a session
 * only starts the clock (the time from the open to the first swap is loading,
 * not a frame). Counters are Glide's own 32-bit gc->stats fields, sampled at
 * window edges; gosd_delta32 survives a wrap and reads an application's
 * grResetTriStats as a restart from zero. */
#define GOSD_WINDOW_MS   500
#define GOSD_CAP10       99999u   /* 9999.9 */
#define GOSD_CAPN        9999999u

typedef struct {
  gosd_u64 freq;                /* timer ticks per second, 0 = no timer */
  int      started;             /* the first swap has been seen */
  gosd_u64 t0, tLast, maxDt;
  gosd_u32 frames;
  gosd_u32 tris0, texdl0, texbytes0;
  /* published at the end of each window */
  int      valid;
  gosd_u32 fps10, ms10, max10;  /* x10: frames per second, average/longest ms */
  gosd_u32 tris, texdl, texkb;  /* per frame */
  gosd_u32 windows;             /* windows published so far */
} gosd_stats_t;

static __inline gosd_u32
gosd_delta32(gosd_u32 now, gosd_u32 then)
{
  const gosd_u32 d = now - then;        /* modulo 2^32: a wrap is a small d */
  return (d > 0x80000000u) ? now : d;   /* "went backwards": reset to 0 since */
}

static __inline gosd_u32
gosd_cap(gosd_u64 v, gosd_u32 cap)
{
  return v > cap ? cap : (gosd_u32) v;
}

static __inline void
gosd_stats_init(gosd_stats_t *s, gosd_u64 freq)
{
  gosd_stats_t z = { 0 };
  *s = z;
  s->freq = freq;
}

/* One swap. Returns 1 when a window was published by this swap. */
static __inline int
gosd_stats_frame(gosd_stats_t *s, gosd_u64 now,
                 gosd_u32 tris, gosd_u32 texdl, gosd_u32 texbytes)
{
  gosd_u64 dt, span;

  if (!s->freq)
    return 0;
  if (!s->started || now < s->tLast) {  /* first swap, or a timer that went back */
    s->started = 1;
    s->t0 = s->tLast = now;
    s->maxDt = 0;
    s->frames = 0;
    s->tris0 = tris;
    s->texdl0 = texdl;
    s->texbytes0 = texbytes;
    return 0;
  }
  dt = now - s->tLast;
  s->tLast = now;
  s->frames++;
  if (dt > s->maxDt)
    s->maxDt = dt;
  span = now - s->t0;
  if (span * 1000u < s->freq * (gosd_u64) GOSD_WINDOW_MS)
    return 0;
  {
    const gosd_u64 f = s->frames;
    const gosd_u64 dTris = gosd_delta32(tris, s->tris0);
    const gosd_u64 dTex = gosd_delta32(texdl, s->texdl0);
    const gosd_u64 dBytes = gosd_delta32(texbytes, s->texbytes0);

    s->fps10 = gosd_cap((f * s->freq * 10u + span / 2) / span, GOSD_CAP10);
    s->ms10  = gosd_cap((span * 10000u + (s->freq * f) / 2) / (s->freq * f), GOSD_CAP10);
    s->max10 = gosd_cap((s->maxDt * 10000u + s->freq / 2) / s->freq, GOSD_CAP10);
    s->tris  = gosd_cap((dTris + f / 2) / f, GOSD_CAPN);
    s->texdl = gosd_cap((dTex + f / 2) / f, GOSD_CAPN);
    s->texkb = gosd_cap((dBytes + f * 512u) / (f * 1024u), GOSD_CAPN);
  }
  s->valid = 1;
  s->windows++;
  s->t0 = now;
  s->maxDt = 0;
  s->frames = 0;
  s->tris0 = tris;
  s->texdl0 = texdl;
  s->texbytes0 = texbytes;
  return 1;
}

/* ==== 5. text ===============================================================
 * Upper case only (the font has no lower case). Every number is capped so a
 * line never passes GOSD_MAXCOLS. */
#define GOSD_MAXLINES 6
#define GOSD_MAXCOLS  24

typedef struct {
  int      valid;               /* a window has been published */
  gosd_u32 fps10, ms10, max10, tris, texdl, texkb;
  gosd_u32 chips, sli, samples, width, height, bpp;
} gosd_view_t;

typedef struct {
  char *p;
  int   n;                      /* characters written, <= GOSD_MAXCOLS */
} gosd_line_t;

static __inline void
gosd_puts(gosd_line_t *l, const char *s)
{
  while (*s && l->n < GOSD_MAXCOLS)
    l->p[l->n++] = *s++;
  l->p[l->n] = 0;
}

static __inline void
gosd_putu(gosd_line_t *l, gosd_u32 v)
{
  char d[12];
  int i = 0;

  do {
    d[i++] = (char) ('0' + v % 10);
    v /= 10;
  } while (v && i < 11);
  while (i > 0 && l->n < GOSD_MAXCOLS)
    l->p[l->n++] = d[--i];
  l->p[l->n] = 0;
}

/* v10 / 10 with one decimal: 1479 -> "147.9" */
static __inline void
gosd_put10(gosd_line_t *l, gosd_u32 v10)
{
  char t[2];
  gosd_putu(l, v10 / 10);
  gosd_puts(l, ".");
  t[0] = (char) ('0' + v10 % 10);
  t[1] = 0;
  gosd_puts(l, t);
}

/* Returns the number of lines; lines[i] is NUL-terminated. */
static __inline int
gosd_format(int mode, const gosd_view_t *v, char lines[GOSD_MAXLINES][GOSD_MAXCOLS + 1])
{
  gosd_line_t l;
  int n = 0;

  if (mode != GOSD_FPS && mode != GOSD_FULL)
    return 0;

  l.p = lines[n++]; l.n = 0; l.p[0] = 0;
  gosd_puts(&l, "FPS ");
  if (v->valid) gosd_put10(&l, v->fps10); else gosd_puts(&l, "--.-");
  if (mode == GOSD_FPS)
    return n;

  l.p = lines[n++]; l.n = 0; l.p[0] = 0;
  gosd_puts(&l, "MS ");
  if (v->valid) gosd_put10(&l, v->ms10); else gosd_puts(&l, "--.-");
  gosd_puts(&l, " MAX ");
  if (v->valid) gosd_put10(&l, v->max10); else gosd_puts(&l, "--.-");

  l.p = lines[n++]; l.n = 0; l.p[0] = 0;
  gosd_puts(&l, "TRI ");
  if (v->valid) gosd_putu(&l, v->tris); else gosd_puts(&l, "--");

  l.p = lines[n++]; l.n = 0; l.p[0] = 0;
  gosd_puts(&l, "TEX ");
  if (v->valid) {
    gosd_putu(&l, v->texdl);
    gosd_puts(&l, " ");
    gosd_putu(&l, v->texkb);
    gosd_puts(&l, "KB");
  } else {
    gosd_puts(&l, "--");
  }

  l.p = lines[n++]; l.n = 0; l.p[0] = 0;
  gosd_puts(&l, "CHIPS ");
  gosd_putu(&l, v->chips);
  gosd_puts(&l, " SLI ");
  gosd_putu(&l, v->sli);
  gosd_puts(&l, " AA ");
  gosd_putu(&l, v->samples);

  l.p = lines[n++]; l.n = 0; l.p[0] = 0;
  gosd_putu(&l, v->width);
  gosd_puts(&l, "X");
  gosd_putu(&l, v->height);
  gosd_puts(&l, "X");
  gosd_putu(&l, v->bpp);
  return n;
}

/* ==== 6. font ===============================================================
 * 5x7, one byte per row, bit 4 = the leftmost column. ASCII 32..95; lower
 * case is drawn as upper case, anything else as '?'. Our own drawing. */
#define GOSD_GW 5
#define GOSD_GH 7

static const unsigned char gosd_font[64][GOSD_GH] = {
  /* ' ' */ {0x00,0x00,0x00,0x00,0x00,0x00,0x00},
  /* '!' */ {0x04,0x04,0x04,0x04,0x04,0x00,0x04},
  /* '"' */ {0x0a,0x0a,0x00,0x00,0x00,0x00,0x00},
  /* '#' */ {0x0a,0x0a,0x1f,0x0a,0x1f,0x0a,0x0a},
  /* '$' */ {0x04,0x0f,0x14,0x0e,0x05,0x1e,0x04},
  /* '%' */ {0x18,0x19,0x02,0x04,0x08,0x13,0x03},
  /* '&' */ {0x0c,0x12,0x14,0x08,0x15,0x12,0x0d},
  /* ''' */ {0x04,0x04,0x00,0x00,0x00,0x00,0x00},
  /* '(' */ {0x02,0x04,0x08,0x08,0x08,0x04,0x02},
  /* ')' */ {0x08,0x04,0x02,0x02,0x02,0x04,0x08},
  /* '*' */ {0x00,0x04,0x15,0x0e,0x15,0x04,0x00},
  /* '+' */ {0x00,0x04,0x04,0x1f,0x04,0x04,0x00},
  /* ',' */ {0x00,0x00,0x00,0x00,0x0c,0x04,0x08},
  /* '-' */ {0x00,0x00,0x00,0x1f,0x00,0x00,0x00},
  /* '.' */ {0x00,0x00,0x00,0x00,0x00,0x0c,0x0c},
  /* '/' */ {0x00,0x01,0x02,0x04,0x08,0x10,0x00},
  /* '0' */ {0x0e,0x11,0x13,0x15,0x19,0x11,0x0e},
  /* '1' */ {0x04,0x0c,0x04,0x04,0x04,0x04,0x0e},
  /* '2' */ {0x0e,0x11,0x01,0x02,0x04,0x08,0x1f},
  /* '3' */ {0x1f,0x02,0x04,0x02,0x01,0x11,0x0e},
  /* '4' */ {0x02,0x06,0x0a,0x12,0x1f,0x02,0x02},
  /* '5' */ {0x1f,0x10,0x1e,0x01,0x01,0x11,0x0e},
  /* '6' */ {0x06,0x08,0x10,0x1e,0x11,0x11,0x0e},
  /* '7' */ {0x1f,0x01,0x02,0x04,0x08,0x08,0x08},
  /* '8' */ {0x0e,0x11,0x11,0x0e,0x11,0x11,0x0e},
  /* '9' */ {0x0e,0x11,0x11,0x0f,0x01,0x02,0x0c},
  /* ':' */ {0x00,0x0c,0x0c,0x00,0x0c,0x0c,0x00},
  /* ';' */ {0x00,0x0c,0x0c,0x00,0x0c,0x04,0x08},
  /* '<' */ {0x02,0x04,0x08,0x10,0x08,0x04,0x02},
  /* '=' */ {0x00,0x00,0x1f,0x00,0x1f,0x00,0x00},
  /* '>' */ {0x08,0x04,0x02,0x01,0x02,0x04,0x08},
  /* '?' */ {0x0e,0x11,0x01,0x02,0x04,0x00,0x04},
  /* '@' */ {0x0e,0x11,0x17,0x15,0x17,0x10,0x0e},
  /* 'A' */ {0x0e,0x11,0x11,0x1f,0x11,0x11,0x11},
  /* 'B' */ {0x1e,0x11,0x11,0x1e,0x11,0x11,0x1e},
  /* 'C' */ {0x0e,0x11,0x10,0x10,0x10,0x11,0x0e},
  /* 'D' */ {0x1c,0x12,0x11,0x11,0x11,0x12,0x1c},
  /* 'E' */ {0x1f,0x10,0x10,0x1e,0x10,0x10,0x1f},
  /* 'F' */ {0x1f,0x10,0x10,0x1e,0x10,0x10,0x10},
  /* 'G' */ {0x0e,0x11,0x10,0x17,0x11,0x11,0x0f},
  /* 'H' */ {0x11,0x11,0x11,0x1f,0x11,0x11,0x11},
  /* 'I' */ {0x0e,0x04,0x04,0x04,0x04,0x04,0x0e},
  /* 'J' */ {0x07,0x02,0x02,0x02,0x02,0x12,0x0c},
  /* 'K' */ {0x11,0x12,0x14,0x18,0x14,0x12,0x11},
  /* 'L' */ {0x10,0x10,0x10,0x10,0x10,0x10,0x1f},
  /* 'M' */ {0x11,0x1b,0x15,0x15,0x11,0x11,0x11},
  /* 'N' */ {0x11,0x11,0x19,0x15,0x13,0x11,0x11},
  /* 'O' */ {0x0e,0x11,0x11,0x11,0x11,0x11,0x0e},
  /* 'P' */ {0x1e,0x11,0x11,0x1e,0x10,0x10,0x10},
  /* 'Q' */ {0x0e,0x11,0x11,0x11,0x15,0x12,0x0d},
  /* 'R' */ {0x1e,0x11,0x11,0x1e,0x14,0x12,0x11},
  /* 'S' */ {0x0f,0x10,0x10,0x0e,0x01,0x01,0x1e},
  /* 'T' */ {0x1f,0x04,0x04,0x04,0x04,0x04,0x04},
  /* 'U' */ {0x11,0x11,0x11,0x11,0x11,0x11,0x0e},
  /* 'V' */ {0x11,0x11,0x11,0x11,0x11,0x0a,0x04},
  /* 'W' */ {0x11,0x11,0x11,0x15,0x15,0x15,0x0a},
  /* 'X' */ {0x11,0x11,0x0a,0x04,0x0a,0x11,0x11},
  /* 'Y' */ {0x11,0x11,0x11,0x0a,0x04,0x04,0x04},
  /* 'Z' */ {0x1f,0x01,0x02,0x04,0x08,0x10,0x1f},
  /* '[' */ {0x0e,0x08,0x08,0x08,0x08,0x08,0x0e},
  /* '\' */ {0x00,0x10,0x08,0x04,0x02,0x01,0x00},
  /* ']' */ {0x0e,0x02,0x02,0x02,0x02,0x02,0x0e},
  /* '^' */ {0x04,0x0a,0x11,0x00,0x00,0x00,0x00},
  /* '_' */ {0x00,0x00,0x00,0x00,0x00,0x00,0x1f},
};

static __inline const unsigned char *
gosd_glyph(int c)
{
  if (c >= 'a' && c <= 'z')
    c = c - 'a' + 'A';
  if (c < 32 || c > 95)
    c = '?';
  return gosd_font[c - 32];
}

/* ==== 7. glyph rectangles ===================================================
 * A glyph as a few disjoint rectangles whose union is exactly its lit pixels
 * (each rectangle is one two-triangle fan on the card). Half-open, in font
 * pixels: [x0,x1) x [y0,y1). Two greedy covers - horizontal runs merged down,
 * vertical runs merged right - and the smaller one is used (a tie keeps the
 * horizontal one). A 5x7 glyph has at most 3 runs per row: <= 21 rectangles. */
#define GOSD_GLYPH_MAXRECTS 21

typedef struct {
  short x0, y0, x1, y1;
} gosd_rect_t;

static __inline int
gosd_bit(const unsigned char rows[GOSD_GH], int x, int y)
{
  return (rows[y] >> (GOSD_GW - 1 - x)) & 1;
}

/* the cover from runs along one axis: horiz = rows of runs, else columns */
static __inline int
gosd_cover(const unsigned char rows[GOSD_GH], int horiz, gosd_rect_t *out)
{
  const int nOuter = horiz ? GOSD_GH : GOSD_GW;   /* rows, or columns */
  const int nInner = horiz ? GOSD_GW : GOSD_GH;
  int n = 0, o, i, k;

  for (o = 0; o < nOuter; o++) {
    i = 0;
    while (i < nInner) {
      int a, b;
      while (i < nInner && !(horiz ? gosd_bit(rows, i, o) : gosd_bit(rows, o, i)))
        i++;
      if (i >= nInner)
        break;
      a = i;
      while (i < nInner && (horiz ? gosd_bit(rows, i, o) : gosd_bit(rows, o, i)))
        i++;
      b = i;
      /* extend a rectangle that ended on the previous row/column at the same span */
      for (k = 0; k < n; k++) {
        if (horiz ? (out[k].x0 == a && out[k].x1 == b && out[k].y1 == o)
                  : (out[k].y0 == a && out[k].y1 == b && out[k].x1 == o))
          break;
      }
      if (k < n) {
        if (horiz) out[k].y1 = (short) (o + 1); else out[k].x1 = (short) (o + 1);
      } else if (n < GOSD_GLYPH_MAXRECTS) {
        if (horiz) {
          out[n].x0 = (short) a; out[n].x1 = (short) b;
          out[n].y0 = (short) o; out[n].y1 = (short) (o + 1);
        } else {
          out[n].y0 = (short) a; out[n].y1 = (short) b;
          out[n].x0 = (short) o; out[n].x1 = (short) (o + 1);
        }
        n++;
      }
    }
  }
  return n;
}

static __inline int
gosd_glyph_rects(const unsigned char rows[GOSD_GH], gosd_rect_t *out)
{
  gosd_rect_t v[GOSD_GLYPH_MAXRECTS];
  const int nh = gosd_cover(rows, 1, out);
  const int nv = gosd_cover(rows, 0, v);
  int i;

  if (nv < nh) {
    for (i = 0; i < nv; i++)
      out[i] = v[i];
    return nv;
  }
  return nh;
}

/* ==== 8. layout =============================================================
 * In font pixels, times the scale: a character cell is 6 wide (5 + a gap) and
 * a line 9 high (7 + 2); the panel has 2 of padding; it sits 4 from the
 * corner. The scale follows the height: 1 below 600 lines, 2 up to 949, 3 up
 * to 1299, 4 above. */
#define GOSD_CW     6
#define GOSD_LH     9
#define GOSD_PAD    2
#define GOSD_MARGIN 4

static __inline int
gosd_scale(unsigned h)
{
  int s = (int) ((h + 100u) / 350u);
  return s < 1 ? 1 : s > 4 ? 4 : s;
}

typedef struct {
  int scale;
  int lines, cols;              /* what fits: the text is cut to this */
  int px0, py0, px1, py1;       /* the panel, screen pixels, half-open */
  int tx, ty;                   /* the first character cell */
} gosd_layout_t;

/* the panel's size for lines x cols at scale s */
static __inline int gosd_panel_w(int cols, int s) { return (cols * GOSD_CW - 1 + 2 * GOSD_PAD) * s; }
static __inline int gosd_panel_h(int lines, int s) { return (lines * GOSD_LH - 2 + 2 * GOSD_PAD) * s; }

/* Returns 0 (and lines/cols 0) when not even one character fits. */
static __inline int
gosd_layout(unsigned w, unsigned h, int pos, int nlines, int maxlen, gosd_layout_t *L)
{
  const int s = gosd_scale(h);
  const int m = GOSD_MARGIN * s;
  int lines = nlines, cols = maxlen;

  L->scale = s;
  if (lines > GOSD_MAXLINES) lines = GOSD_MAXLINES;
  if (cols > GOSD_MAXCOLS) cols = GOSD_MAXCOLS;
  while (cols > 0 && gosd_panel_w(cols, s) + 2 * m > (int) w)
    cols--;
  while (lines > 0 && gosd_panel_h(lines, s) + 2 * m > (int) h)
    lines--;
  if (lines <= 0 || cols <= 0) {
    L->lines = L->cols = 0;
    L->px0 = L->py0 = L->px1 = L->py1 = L->tx = L->ty = 0;
    return 0;
  }
  L->lines = lines;
  L->cols = cols;
  L->px0 = (pos == GOSD_POS_TR || pos == GOSD_POS_BR) ? (int) w - m - gosd_panel_w(cols, s) : m;
  L->py0 = (pos == GOSD_POS_BL || pos == GOSD_POS_BR) ? (int) h - m - gosd_panel_h(lines, s) : m;
  L->px1 = L->px0 + gosd_panel_w(cols, s);
  L->py1 = L->py0 + gosd_panel_h(lines, s);
  L->tx = L->px0 + GOSD_PAD * s;
  L->ty = L->py0 + GOSD_PAD * s;
  return 1;
}

/* ==== 9. the rectangle list =================================================
 * out[0] is the panel, out[1..] the text, all in screen pixels (top-down y),
 * half-open, inside [0,w) x [0,h) and - the text - inside the panel. Returns
 * the count (0 when nothing fits); never writes more than max. */
#define GOSD_MAXRECTS (1 + GOSD_MAXLINES * GOSD_MAXCOLS * GOSD_GLYPH_MAXRECTS)

static __inline int
gosd_build(char lines[GOSD_MAXLINES][GOSD_MAXCOLS + 1], int nlines,
           unsigned w, unsigned h, int pos, gosd_rect_t *out, int max,
           gosd_layout_t *L)
{
  int maxlen = 0, i, j, k, n = 0;

  for (i = 0; i < nlines && i < GOSD_MAXLINES; i++) {
    int len = 0;
    while (len < GOSD_MAXCOLS && lines[i][len])
      len++;
    if (len > maxlen)
      maxlen = len;
  }
  if (max < 1 || !gosd_layout(w, h, pos, nlines, maxlen, L))
    return 0;
  out[n].x0 = (short) L->px0; out[n].y0 = (short) L->py0;
  out[n].x1 = (short) L->px1; out[n].y1 = (short) L->py1;
  n++;
  for (i = 0; i < L->lines; i++) {
    for (j = 0; j < L->cols && lines[i][j]; j++) {
      gosd_rect_t g[GOSD_GLYPH_MAXRECTS];
      const int s = L->scale;
      const int gx = L->tx + j * GOSD_CW * s, gy = L->ty + i * GOSD_LH * s;
      const int ng = gosd_glyph_rects(gosd_glyph((unsigned char) lines[i][j]), g);
      for (k = 0; k < ng; k++) {
        if (n >= max)
          return n;
        out[n].x0 = (short) (gx + g[k].x0 * s);
        out[n].y0 = (short) (gy + g[k].y0 * s);
        out[n].x1 = (short) (gx + g[k].x1 * s);
        out[n].y1 = (short) (gy + g[k].y1 * s);
        n++;
      }
    }
  }
  return n;
}

/* The card's y for a screen-row edge: with the lower-left origin
 * (fbzMode SST_YORIGIN) the game's y counts from the bottom, and the overlay
 * keeps the game's origin rather than switch it (grSstOrigin touches
 * renderMode and sliCtrl), so its rows are mirrored: edge y -> h - y. */
static __inline int
gosd_hw_y(int y, unsigned h, int lowerLeft)
{
  return lowerLeft ? (int) h - y : y;
}

/* FIFO bytes for n rectangles: a packet-3 header + 4 vertices of x,y floats */
#define GOSD_RECT_BYTES (4 + 4 * 2 * 4)

/* FIFO bytes of the register writes one drawn frame costs (set + restore),
 * packet-4 headers included: the main group (fbzColorPath, alphaMode, fbzMode,
 * clipLeftRight, clipBottomTop) twice, the colour pair three times, and twice
 * each of what applies - a nopCMD (texturing was on), the guard-band clip
 * pair, fogMode, stencilMode, the FBI combineMode. */
static __inline unsigned
gosd_reg_bytes(int texOn, int gbc, int fog, int stencil, int combine)
{
  unsigned dw = 2 * (1 + 5) + 3 * (1 + 2);
  if (texOn)   dw += 2 * (1 + 1);
  if (gbc)     dw += 2 * (1 + 2);
  if (fog)     dw += 2 * (1 + 1);
  if (stencil) dw += 2 * (1 + 1);
  if (combine) dw += 2 * (1 + 1);
  return dw * 4;
}

/* ==== 10. register values ===================================================
 * The bits below are h3defs.h's (gosd.c pins every one at compile time). The
 * overlay draws flat colour: constant colour and alpha from c0, no texture,
 * blended (src alpha, 1 - src alpha) with the destination alpha kept, no
 * depth/stencil/fog/chroma/stipple/alpha test, every pixel of the screen
 * reachable; the game's y origin, dither and 2-pixel-per-clock setup stay. */
/* fbzMode */
#define GOSD_FBZ_ENRECTCLIP          (1u << 0)
#define GOSD_FBZ_ENCHROMAKEY         (1u << 1)
#define GOSD_FBZ_ENSTIPPLE           (1u << 2)
#define GOSD_FBZ_WBUFFER             (1u << 3)
#define GOSD_FBZ_ENDEPTHBUFFER       (1u << 4)
#define GOSD_FBZ_ZFUNC_SHIFT         5
#define GOSD_FBZ_ZFUNC               (7u << 5)
#define GOSD_FBZ_RGBWRMASK           (1u << 9)
#define GOSD_FBZ_ZAWRMASK            (1u << 10)
#define GOSD_FBZ_ENSTIPPLEPATTERN    (1u << 12)
#define GOSD_FBZ_ENALPHAMASK         (1u << 13)
#define GOSD_FBZ_ENZBIAS             (1u << 16)
#define GOSD_FBZ_YORIGIN             (1u << 17)
#define GOSD_FBZ_ENALPHABUFFER       (1u << 18)
#define GOSD_FBZ_ZCMP_ZACOLOR        (1u << 20)
#define GOSD_FBZ_DEPTH_FLOAT_SEL     (1u << 21)
#define GOSD_CMP_ALWAYS              7u   /* GR_CMP_ALWAYS */
/* fbzColorPath */
#define GOSD_FCP_RGBSELECT_SHIFT     0
#define GOSD_FCP_ASELECT_SHIFT       2
#define GOSD_FCP_LOCALSELECT         (1u << 4)    /* local colour = c0 */
#define GOSD_FCP_ALOCAL_C0           (1u << 5)    /* local alpha = c0's */
#define GOSD_FCP_CC_ZERO_OTHER       (1u << 8)
#define GOSD_FCP_CC_ADD_CLOCAL       (1u << 14)
#define GOSD_FCP_CCA_ZERO_OTHER      (1u << 17)
#define GOSD_FCP_CCA_ADD_ALOCAL      (1u << 24)
#define GOSD_FCP_PARMADJUST          (1u << 26)
#define GOSD_FCP_ENTEXTUREMAP        (1u << 27)
#define GOSD_FCP_RGBAZ_CLAMP         (1u << 28)
#define GOSD_FCP_COLUMN_BAND         (3u << 30)   /* _grSstSetColumnsOfNWidth's */
#define GOSD_OTHER_CONSTANT          2u           /* GR_COMBINE_OTHER_CONSTANT (c1) */
/* fogMode: the fog equation and the alpha-blend operation bits (reverse/sub) */
#define GOSD_FOG_ENFOGGING           (1u << 0)
#define GOSD_FOG_FOGADD              (1u << 1)
#define GOSD_FOG_FOGMULT             (1u << 2)
#define GOSD_FOG_ALPHA               (1u << 3)
#define GOSD_FOG_Z                   (1u << 4)
#define GOSD_FOG_CONSTANT            (1u << 5)
#define GOSD_FOG_RGB_BLEND_REVERSE   (1u << 8)
#define GOSD_FOG_RGB_BLEND_SUB       (1u << 9)
#define GOSD_FOG_A_BLEND_REVERSE     (1u << 10)
#define GOSD_FOG_A_BLEND_SUB         (1u << 11)
#define GOSD_FOG_OFF (GOSD_FOG_ENFOGGING | GOSD_FOG_FOGADD | GOSD_FOG_FOGMULT | \
                      GOSD_FOG_ALPHA | GOSD_FOG_Z | GOSD_FOG_CONSTANT | \
                      GOSD_FOG_RGB_BLEND_REVERSE | GOSD_FOG_RGB_BLEND_SUB | \
                      GOSD_FOG_A_BLEND_REVERSE | GOSD_FOG_A_BLEND_SUB)
/* alphaMode */
#define GOSD_AM_ENALPHABLEND         (1u << 4)
#define GOSD_AM_RGBSRCFACT_SHIFT     8
#define GOSD_AM_RGBDSTFACT_SHIFT     12
#define GOSD_AM_ASRCFACT_SHIFT       16
#define GOSD_AM_ADSTFACT_SHIFT       20
#define GOSD_BLEND_ZERO              0u   /* GR_BLEND_* */
#define GOSD_BLEND_SRC_ALPHA         1u
#define GOSD_BLEND_ONE               4u
#define GOSD_BLEND_ONE_MINUS_SRC_ALPHA 5u
/* stencilMode / combineMode (Napalm) */
#define GOSD_SM_ENABLE               (1u << 24)
#define GOSD_CM_USE_COMBINE_MODE     (1u << 31)
/* clip registers */
#define GOSD_CLIPLEFT_SHIFT          16
#define GOSD_CLIPRIGHT_SHIFT         0
#define GOSD_CLIPBOTTOM_SHIFT        16
#define GOSD_CLIPTOP_SHIFT           0

static __inline gosd_u32
gosd_fbzmode(gosd_u32 shadow)
{
  gosd_u32 v = shadow;
  v &= ~(GOSD_FBZ_ENCHROMAKEY | GOSD_FBZ_ENSTIPPLE | GOSD_FBZ_WBUFFER |
         GOSD_FBZ_ENDEPTHBUFFER | GOSD_FBZ_ZFUNC | GOSD_FBZ_ZAWRMASK |
         GOSD_FBZ_ENSTIPPLEPATTERN | GOSD_FBZ_ENALPHAMASK | GOSD_FBZ_ENZBIAS |
         GOSD_FBZ_ENALPHABUFFER | GOSD_FBZ_ZCMP_ZACOLOR | GOSD_FBZ_DEPTH_FLOAT_SEL);
  v |= GOSD_FBZ_ENRECTCLIP | GOSD_FBZ_RGBWRMASK | (GOSD_CMP_ALWAYS << GOSD_FBZ_ZFUNC_SHIFT);
  return v;                     /* YORIGIN, dither and the rest: the game's */
}

static __inline gosd_u32
gosd_fbzcolorpath(gosd_u32 shadow)
{
  return (shadow & (GOSD_FCP_PARMADJUST | GOSD_FCP_RGBAZ_CLAMP | GOSD_FCP_COLUMN_BAND)) |
         (GOSD_OTHER_CONSTANT << GOSD_FCP_RGBSELECT_SHIFT) |
         (GOSD_OTHER_CONSTANT << GOSD_FCP_ASELECT_SHIFT) |
         GOSD_FCP_LOCALSELECT | GOSD_FCP_ALOCAL_C0 |
         GOSD_FCP_CC_ZERO_OTHER | GOSD_FCP_CC_ADD_CLOCAL |
         GOSD_FCP_CCA_ZERO_OTHER | GOSD_FCP_CCA_ADD_ALOCAL;
}

static __inline gosd_u32
gosd_alphamode(void)
{
  return GOSD_AM_ENALPHABLEND |
         (GOSD_BLEND_SRC_ALPHA << GOSD_AM_RGBSRCFACT_SHIFT) |
         (GOSD_BLEND_ONE_MINUS_SRC_ALPHA << GOSD_AM_RGBDSTFACT_SHIFT) |
         (GOSD_BLEND_ZERO << GOSD_AM_ASRCFACT_SHIFT) |
         (GOSD_BLEND_ONE << GOSD_AM_ADSTFACT_SHIFT);
}

/* These three return 1 (and the value to draw with) only when the game's
 * register must change - otherwise it is neither written nor restored. */
static __inline int
gosd_fogmode(gosd_u32 shadow, gosd_u32 *v)
{
  *v = shadow & ~GOSD_FOG_OFF;
  return (shadow & GOSD_FOG_OFF) != 0;
}

static __inline int
gosd_stencilmode(gosd_u32 shadow, gosd_u32 *v)
{
  *v = 0;                       /* disabled, write mask 0 (h3defs.h's rule) */
  return shadow != 0;
}

static __inline int
gosd_combinemode(gosd_u32 shadow, gosd_u32 *v)
{
  *v = shadow & ~GOSD_CM_USE_COMBINE_MODE;
  return (shadow & GOSD_CM_USE_COMBINE_MODE) != 0;
}

/* what grClipWindow(0, 0, w, h) puts in clipLeftRight / clipBottomTop */
static __inline void
gosd_clip(unsigned w, unsigned h, gosd_u32 *leftRight, gosd_u32 *bottomTop)
{
  *leftRight = (0u << GOSD_CLIPLEFT_SHIFT) | ((gosd_u32) w << GOSD_CLIPRIGHT_SHIFT);
  *bottomTop = (0u << GOSD_CLIPBOTTOM_SHIFT) | ((gosd_u32) h << GOSD_CLIPTOP_SHIFT);
}

/* ... and in the guard-band pair clipLeftRight1 / clipBottomTop1, which
 * _grValidateState writes with FX_GLIDE_GBC (the default): the window
 * widened to even edges, and - upstream's formula kept exactly, so the value
 * is the one Glide itself writes for this window - both y edges shifted by
 * SST_CLIPTOP_SHIFT (gglide.c _grClipNormalizeAndGenerateRegValues). */
static __inline void
gosd_clip1(unsigned w, unsigned h, gosd_u32 *leftRight1, gosd_u32 *bottomTop1)
{
  gosd_u32 minx = 0, miny = 0, maxx = w, maxy = h;

  if (minx & 1) minx--;
  if (miny & 1) miny--;
  if (maxx & 1) maxx++;
  if (maxy & 1) maxy++;
  *leftRight1 = (minx << GOSD_CLIPLEFT_SHIFT) | (maxx << GOSD_CLIPRIGHT_SHIFT);
  *bottomTop1 = (miny << GOSD_CLIPTOP_SHIFT) | (maxy << GOSD_CLIPTOP_SHIFT);
}

/* the texture-mapping bit changes: Glide queues a nopCMD then (distate.c) */
static __inline int
gosd_tex_on(gosd_u32 fbzColorPath)
{
  return (fbzColorPath & GOSD_FCP_ENTEXTUREMAP) != 0;
}

/* ==== 11. colours (hardware ARGB, as c0/c1 take them) ===================== */
#define GOSD_PANEL_ARGB 0x90000000u   /* black, 56 % opaque */
#define GOSD_TEXT_ARGB  0xffffff00u   /* opaque yellow */

#endif /* GOSD_H */
