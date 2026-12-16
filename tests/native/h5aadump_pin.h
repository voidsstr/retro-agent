/*
** h5aadump.h - [retro3dfx AAD] the per-chip AA SAMPLE DUMP of the h5 (VSA-100)
** Glide, as pure functions: no Win32, no Glide types, no hardware access.
** glide3/src/gaadump.c calls these, and the retro-agent native test
** tests/native/test_h5_aadump.c includes this very file (or its byte-identical
** pin h5aadump_pin.h), so the test runs the code the DLL runs.
**
** WHY (research voodoo-cleanroom/docs/research/doom3-v5/r08-quincunx-aa.md,
** design note impl-aafscan.md). The V5 6000's 4-sample AA (cfg 7) is merged
** at SCAN-OUT: every chip holds the whole frame at its own sample offset,
** feeder chips 1 and 3 stream their pixels into chips 0 and 2, and chips 0
** and 2 add in the analog domain. The Quincunx resolve filters (h5aafilter.h)
** act there too, in a feeder's overlay scaler. No framebuffer read can show
** that picture, so voodoo-cleanroom/tools/aaf_scanout.py rebuilds it in
** software from each chip's raw sample buffer and the AA/scaler registers.
** This dump provides those inputs, and nothing else:
**   - THE PROVEN READ ONLY: grLfbLock(GR_LFB_READ_ONLY, GR_BUFFER_BACKBUFFER,
**     GR_LFBWRITEMODE_ANY, GR_ORIGIN_UPPER_LEFT, FXFALSE) - the lock our ICD's
**     glReadPixels takes (fxdd.c fxDDReadPixels8888) - under
**     RETRO_GLIDE_AA_LFB_READ=1 and vcr-kmd's vendor recipe. Quake III and
**     Quake II read the back buffer that way at 640x480, 800x600 and 1024x768
**     x32 at cfg 6, 7 and 8 on .124 on 2026-12-15 (perf_1215/aa_rounds,
**     readback_cfg*), one full frame per process. At cfg 7/8 that read returns
**     chip 0's PRIMARY sample, raw - the depth aperture covers every tiled
**     buffer, 3dfx's NT miniport: "we just punt and only return aliased data
**     (color from the first chip)" (SLIAA.C:2384-2390); at cfg 6 it is the
**     hardware's read merge of the owning SLI pair (DIV4: (2A + 2B) / 4).
**     Nothing in Glide or our ICD combines samples in software on that path.
**   - CHIPS 1-3 ARE NOT READABLE: vcr-kmd maps every slave's memBase1 at one
**     shared address, and Glide's only per-chip read (hwcAAReadRegion16, via
**     FX_GLIDE_SCREENSHOT_KEY) remaps BARs and writes 0 into cfgAALfbCtrl -
**     READ_EN off, the state that froze every AA session in September; the dump
**     refuses to arm while that key is set. All four chips run one broadcast
**     command stream and at 32 bpp differ only in their aaCtrl sample offset,
**     so chip c's buffer is REPRODUCED by a separate process in which chip 0
**     renders with chip c's offset (FX_GLIDE_AA4_OFFSET_X0/_Y0 = chip c's
**     string); RETRO_GLIDE_AA_DUMP_AS=<layout>:<c> names it, and the name is
**     checked against the offset chip 0 really carries (h5AadAsCheck) - a file
**     is never labelled with a sample it does not hold.
**   - every AA/scaler register the model needs, READ back - the dump never
**     writes a register: no MMIO store, no config write, no DAC address write,
**     and in lock:<k> mode no FIFO write either (it reads inside the
**     application's own lock).
**
** Sections: 1 the switches; 2 the arming decision; 3 the proven AA read
** controls (cfgAALfbCtrl / cfgAADepthBufferAperture as the vendor recipe left
** them on .124 - the safety precondition of every read); 4 what a dump stands
** for (the sample check); 5 the copy (the ICD's order, one load per pixel);
** 6 file names, CRC-32 and a small JSON writer for the headers.
*/
#ifndef H5AADUMP_H_INCLUDED
#define H5AADUMP_H_INCLUDED

#ifndef H5AAFILTER_H_INCLUDED
#error "include h5aafilter.h before h5aadump.h: the sample check uses its Q4 tables"
#endif

/* ---- 1. the switches (process environment only: plain getenv in gaadump.c) ----
 * RETRO_GLIDE_AA_DUMP=<existing local directory>   arms the dump
 * RETRO_GLIDE_AA_LFB_READ=1                        REQUIRED as well (glfb.c's opt-in)
 * RETRO_GLIDE_AA_DUMP_AT=lock:<k>[,<k>...]         the k-th ICD-shaped READ lock of the
 *                        | swap:<n>[,<n>...]       back buffer (default lock:1), or the
 *                                                  top of the n-th grBufferSwap of the open
 * RETRO_GLIDE_AA_DUMP_MAX=1..4                     dumps per process (default 1)
 * RETRO_GLIDE_AA_DUMP_REGS=0|1|2                   0 the safety reads only (DEFAULT); 1 + every
 *                                                  chip's video registers - the slaves' were
 *                                                  never read on .124 until Round B, so 1 needs
 *                                                  vcr-kmd Diag\AaDumpSlaveRegs = 1 (the lead
 *                                                  sets it once Round B ran clean); 2 + never-
 *                                                  read ones (needs ATTENDED as well)
 * RETRO_GLIDE_AA_DUMP_AS=<layout>:<chip>           own (default) | stock | qx_sharp |
 *                                                  qx_smooth | cfg6, chip 0..3
 * RETRO_GLIDE_AA_DUMP_TAG=<text>                   recorded in every header
 * RETRO_GLIDE_AA_DUMP_ATTENDED=1                   someone is at the box: allows REGS=2 and
 *                                                  swap:<n>; ENVELOPE_OFF needs it too
 * RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF=1               lifts the envelope (16 bpp, > 1024x768) -
 *                                                  only with ATTENDED=1. Being attended does
 *                                                  NOT lift it: a game that opens at a mode it
 *                                                  was not asked for is still refused
 */
#define H5AAD_AT_NONE      0
#define H5AAD_AT_LOCK      1    /* inside the application's k-th matching READ lock */
#define H5AAD_AT_SWAP      2    /* the dump's own ICD-shaped lock, top of swap n */
#define H5AAD_AT_VALUES    4    /* values per list */
#define H5AAD_AT_MAXVAL    10000000UL
#define H5AAD_DUMPS_CAP    4UL  /* RETRO_GLIDE_AA_DUMP_MAX ceiling, per process */
#define H5AAD_DIR_MAX      180  /* RETRO_GLIDE_AA_DUMP characters */
#define H5AAD_TAG_MAX      40

#define H5AAD_AS_OWN       0    /* chip 0's own sample in this session */
#define H5AAD_AS_STOCK     1    /* chip c of the stock 4x rotated grid (row 11) */
#define H5AAD_AS_QX_SHARP  2    /* chip c of Q4 sharper's positions (h5aafilter.h) */
#define H5AAD_AS_QX_SMOOTH 3    /* chip c of Q4 smoother's positions */
#define H5AAD_AS_CFG6      4    /* chip c of stock 2x on 4 chips (row 10: 0/2 = A, 1/3 = B) */

typedef struct {
  int           kind;                     /* H5AAD_AT_* */
  unsigned long n[H5AAD_AT_VALUES];
  unsigned long count;
} h5AadAt;

static __inline int
h5AadUnset(const char *s)
{
  return s == 0 || *s == '\0';
}

/* a whole-word, case-insensitive compare of s against w */
static __inline int
h5AadIs(const char *s, const char *w)
{
  if (!s)
    return 0;
  for (; *s && *w; s++, w++) {
    char a = *s, b = *w;
    if (a >= 'A' && a <= 'Z') a = (char) (a - 'A' + 'a');
    if (b >= 'A' && b <= 'Z') b = (char) (b - 'A' + 'a');
    if (a != b)
      return 0;
  }
  return *s == '\0' && *w == '\0';
}

/* a decimal 1..max at *p, advancing *p past it; 0 when not one */
static __inline int
h5AadNum(const char **p, unsigned long max, unsigned long *out)
{
  unsigned long v = 0;
  int digits = 0;
  while (**p >= '0' && **p <= '9') {
    v = v * 10UL + (unsigned long) (**p - '0');
    if (v > max)
      return 0;
    (*p)++;
    digits++;
  }
  if (!digits || v == 0)
    return 0;
  *out = v;
  return 1;
}

/* "lock:1", "lock:1,3", "swap:400", "swap:400,800" -> 1 (unset -> lock:1);
 * anything else -> 0, never a guess */
static __inline int
h5AadParseAt(const char *s, h5AadAt *at)
{
  const char *p;
  unsigned long i, j;
  at->kind = H5AAD_AT_NONE;
  at->count = 0;
  if (h5AadUnset(s)) {
    at->kind = H5AAD_AT_LOCK;
    at->n[0] = 1;
    at->count = 1;
    return 1;
  }
  if ((s[0] == 'l' || s[0] == 'L') && (s[1] == 'o' || s[1] == 'O') && (s[2] == 'c' || s[2] == 'C') &&
      (s[3] == 'k' || s[3] == 'K') && s[4] == ':') {
    at->kind = H5AAD_AT_LOCK;
  } else if ((s[0] == 's' || s[0] == 'S') && (s[1] == 'w' || s[1] == 'W') &&
             (s[2] == 'a' || s[2] == 'A') && (s[3] == 'p' || s[3] == 'P') && s[4] == ':') {
    at->kind = H5AAD_AT_SWAP;
  } else
    return 0;
  p = s + 5;
  for (;;) {
    if (at->count >= H5AAD_AT_VALUES || !h5AadNum(&p, H5AAD_AT_MAXVAL, &at->n[at->count])) {
      at->kind = H5AAD_AT_NONE;
      return 0;
    }
    at->count++;
    if (*p == '\0')
      break;
    if (*p != ',') {
      at->kind = H5AAD_AT_NONE;
      return 0;
    }
    p++;
  }
  for (i = 0; i < at->count; i++)
    for (j = i + 1; j < at->count; j++)
      if (at->n[i] == at->n[j]) {
        at->kind = H5AAD_AT_NONE;
        return 0;
      }
  return 1;
}

/* is n one of at's values for this trigger kind */
static __inline int
h5AadAtHits(const h5AadAt *at, int kind, unsigned long n)
{
  unsigned long i;
  if (at->kind != kind)
    return 0;
  for (i = 0; i < at->count; i++)
    if (at->n[i] == n)
      return 1;
  return 0;
}

/* RETRO_GLIDE_AA_DUMP_MAX: unset -> 1; "1".."4" -> that; else 0 (refused) */
static __inline int
h5AadParseMax(const char *s, unsigned long *max)
{
  const char *p = s;
  unsigned long v;
  if (h5AadUnset(s)) {
    *max = 1;
    return 1;
  }
  if (!h5AadNum(&p, H5AAD_DUMPS_CAP, &v) || *p)
    return 0;
  *max = v;
  return 1;
}

/* RETRO_GLIDE_AA_DUMP_REGS: unset -> 0 (the safety reads only); "0" / "1" /
 * "2"; else 0 (refused) */
static __inline int
h5AadParseRegs(const char *s, int *regs)
{
  if (h5AadUnset(s)) {
    *regs = 0;
    return 1;
  }
  if ((s[0] == '0' || s[0] == '1' || s[0] == '2') && s[1] == '\0') {
    *regs = s[0] - '0';
    return 1;
  }
  return 0;
}

/* "1" -> 1; unset / "0" -> 0; anything else -> 0 with *known = 0 */
static __inline int
h5AadFlag(const char *s, int *known)
{
  *known = 1;
  if (h5AadUnset(s) || (s[0] == '0' && s[1] == '\0'))
    return 0;
  if (s[0] == '1' && s[1] == '\0')
    return 1;
  *known = 0;
  return 0;
}

/* RETRO_GLIDE_AA_DUMP_AS: unset / "own" / "own:0" -> own:0; "<layout>:<chip>"
 * with chip 0..3 -> 1; anything else -> 0 */
static __inline int
h5AadParseAs(const char *s, int *layout, unsigned long *chip)
{
  static const struct { const char *w; int layout; } names[] = {
    { "own", H5AAD_AS_OWN }, { "stock", H5AAD_AS_STOCK }, { "qx_sharp", H5AAD_AS_QX_SHARP },
    { "qx_smooth", H5AAD_AS_QX_SMOOTH }, { "cfg6", H5AAD_AS_CFG6 } };
  char word[16];
  unsigned long i, n = 0;
  *layout = H5AAD_AS_OWN;
  *chip = 0;
  if (h5AadUnset(s) || h5AadIs(s, "own"))
    return 1;
  while (s[n] && s[n] != ':' && n + 1 < sizeof word) {
    word[n] = s[n];
    n++;
  }
  word[n] = '\0';
  if (s[n] != ':' || s[n + 1] < '0' || s[n + 1] > '3' || s[n + 2] != '\0')
    return 0;
  for (i = 0; i < sizeof names / sizeof names[0]; i++)
    if (h5AadIs(word, names[i].w)) {
      *layout = names[i].layout;
      *chip = (unsigned long) (s[n + 1] - '0');
      return *layout != H5AAD_AS_OWN || *chip == 0;     /* "own" is chip 0's own */
    }
  return 0;
}

static __inline const char *
h5AadAsName(int layout)
{
  switch (layout) {
  case H5AAD_AS_STOCK:     return "stock";
  case H5AAD_AS_QX_SHARP:  return "qx_sharp";
  case H5AAD_AS_QX_SMOOTH: return "qx_smooth";
  case H5AAD_AS_CFG6:      return "cfg6";
  }
  return "own";
}

/* RETRO_GLIDE_AA_DUMP's shape: an absolute local path "X:\..." - never a share
 * (3 MB written mid-game over SMB), never "..", printable, short enough for
 * the file names after it */
static __inline int
h5AadDirShapeOk(const char *s)
{
  unsigned long i;
  if (h5AadUnset(s))
    return 0;
  if (!((s[0] >= 'A' && s[0] <= 'Z') || (s[0] >= 'a' && s[0] <= 'z')) || s[1] != ':' ||
      (s[2] != '\\' && s[2] != '/'))
    return 0;
  for (i = 0; s[i]; i++) {
    unsigned char c = (unsigned char) s[i];
    if (i >= H5AAD_DIR_MAX || c < 0x20 || c >= 0x7f || c == '*' || c == '?' || c == '"' ||
        c == '<' || c == '>' || c == '|' || (c == ':' && i != 1))
      return 0;
    if (c == '.' && s[i + 1] == '.')
      return 0;
  }
  return 1;
}

/* the tag as recorded: [A-Za-z0-9_.-], anything else '_', at most 40 */
static __inline void
h5AadTag(const char *s, char *out, unsigned long size)
{
  unsigned long i = 0;
  if (s)
    for (; s[i] && i + 1 < size && i < H5AAD_TAG_MAX; i++) {
      char c = s[i];
      out[i] = ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                c == '_' || c == '.' || c == '-') ? c : '_';
    }
  out[i] = '\0';
}

/* ---- 2. the arming decision -------------------------------------------------- */

/* the shapes whose AA LFB read ran clean on .124 (2026-12-15, vendor recipe) */
#define H5AAD_SHAPE_OTHER  (-1)   /* multi-chip AA never read on this board: refused */
#define H5AAD_SHAPE_PLAIN  0      /* no multi-chip AA (cfg 5 SLI, one chip): an ordinary read */
#define H5AAD_SHAPE_CFG6   6      /* 4 chips, 2-way SLI, 2 samples: the pair's read merge */
#define H5AAD_SHAPE_CFG7   7      /* 4 chips, no SLI, 4 samples, one per chip: chip 0's primary */
#define H5AAD_SHAPE_CFG8   8      /* 4 chips, no SLI, 8 samples, two per chip: chip 0's primary */

static __inline int
h5AadShape(unsigned long chips, unsigned long pixelSample, unsigned long sli,
           unsigned long samplesPerChip)
{
  if (pixelSample <= 1 || chips <= 1)
    return H5AAD_SHAPE_PLAIN;
  if (chips == 4 && pixelSample == 2 && sli == 2 && samplesPerChip == 1)
    return H5AAD_SHAPE_CFG6;
  if (chips == 4 && pixelSample == 4 && sli == 1 && samplesPerChip == 1)
    return H5AAD_SHAPE_CFG7;
  if (chips == 4 && pixelSample == 8 && sli == 1 && samplesPerChip == 2)
    return H5AAD_SHAPE_CFG8;
  return H5AAD_SHAPE_OTHER;
}

/* what the read returns, for the headers */
static __inline const char *
h5AadShapeMerge(int shape)
{
  switch (shape) {
  case H5AAD_SHAPE_PLAIN: return "none - one sample per pixel (no multi-chip AA)";
  case H5AAD_SHAPE_CFG6:  return "the hardware read merge of the owning SLI pair, (2A + 2B) / 4";
  case H5AAD_SHAPE_CFG7:  return "none - chip 0's primary sample (the depth aperture covers every "
                                 "tiled buffer: the vendor's 'punt')";
  case H5AAD_SHAPE_CFG8:  return "none - chip 0's primary sample (the depth aperture covers every "
                                 "tiled buffer: the vendor's 'punt')";
  }
  return "never read on this board";
}

/* every fact the decision needs, gathered by gaadump.c */
typedef struct {
  int           dumpSet;          /* RETRO_GLIDE_AA_DUMP holds a value */
  int           dirShapeOk;       /* ... of h5AadDirShapeOk's shape */
  int           dirExists;        /* ... and names an existing directory */
  int           lfbReadOptIn;     /* RETRO_GLIDE_AA_LFB_READ is exactly "1" */
  int           atOk, maxOk, regsOk, asOk, attendedOk, envelopeOffOk;
  int           atKind;           /* H5AAD_AT_LOCK / H5AAD_AT_SWAP */
  int           regs;             /* 0 / 1 / 2 */
  int           attended;
  int           envelopeOff;      /* RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF=1 */
  int           slaveRegsPresent; /* HKLM ...\vcrmp\Diag\AaDumpSlaveRegs present */
  unsigned long slaveRegs;        /* ... and its value: 1 once Round B proved the slave reads */
  int           screenshotKey;    /* FX_GLIDE_SCREENSHOT_KEY set (environment or glide key) */
  int           a0ReadAbort;      /* FX_GLIDE_A0_READ_ABORT set (environment or glide key) */
  int           aafFilter;        /* FX_GLIDE_AA_FILTER asks for something but the stock merge */
  int           killPresent;      /* HKLM ...\vcrmp\Diag\AaDump present */
  unsigned long kill;
  int           recipePresent;    /* HKLM ...\vcrmp\Diag\SliAAVendorRecipe present */
  unsigned long recipe;
  int           windowed, forced32;
  unsigned long chips, pixelSample, sli, samplesPerChip;
  unsigned long xRes, yRes, bytesPerPixel;
  int           video2x;          /* the master's vidProcCfg bit 26, read at the open */
  int           freeKnown;
  unsigned long freeMB, needMB;
} h5AadFacts;

#define H5AAD_ENVELOPE_PIXELS (1024UL * 768UL)

/* NULL = armed; else why not (one line, for C:\glideaa.log) */
static __inline const char *
h5AadArmWhyNot(const h5AadFacts *f)
{
  int shape;
  if (!f->dumpSet)
    return "RETRO_GLIDE_AA_DUMP is not set";
  if (f->killPresent && f->kill == 0)
    return "Diag\\AaDump = 0 (the kill switch)";
  if (!f->lfbReadOptIn)
    return "RETRO_GLIDE_AA_LFB_READ is not exactly 1 - the dump reads only through the opted-in "
           "AA read path, and needs both switches";
  if (!f->dirShapeOk)
    return "RETRO_GLIDE_AA_DUMP must name a local directory, X:\\... (no share, no '..')";
  if (!f->dirExists)
    return "RETRO_GLIDE_AA_DUMP names no existing directory (the dump creates none)";
  if (!f->atOk)
    return "RETRO_GLIDE_AA_DUMP_AT is not lock:<k>[,<k>] or swap:<n>[,<n>] (at most 4 values)";
  if (!f->maxOk)
    return "RETRO_GLIDE_AA_DUMP_MAX is not 1..4";
  if (!f->regsOk)
    return "RETRO_GLIDE_AA_DUMP_REGS is not 0, 1 or 2";
  if (!f->asOk)
    return "RETRO_GLIDE_AA_DUMP_AS is not own, or stock|qx_sharp|qx_smooth|cfg6:<0-3>";
  if (!f->attendedOk)
    return "RETRO_GLIDE_AA_DUMP_ATTENDED is not 0 or 1";
  if (!f->envelopeOffOk)
    return "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF is not 0 or 1";
  if (f->envelopeOff && !f->attended)
    return "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF=1 reads outside the proven envelope - only with "
           "RETRO_GLIDE_AA_DUMP_ATTENDED=1 as well";
  if (f->regs >= 1 && !(f->slaveRegsPresent && f->slaveRegs == 1))
    return "RETRO_GLIDE_AA_DUMP_REGS>=1 reads the slave chips' video registers, never read on "
           "this board until impl-quincunx's Round B - only with vcr-kmd Diag\\AaDumpSlaveRegs = 1 "
           "(set once Round B ran clean); REGS=0 reads the safety controls only";
  if (f->regs == 2 && !f->attended)
    return "RETRO_GLIDE_AA_DUMP_REGS=2 reads registers never read under AA on this board - "
           "only with RETRO_GLIDE_AA_DUMP_ATTENDED=1";
  if (f->atKind == H5AAD_AT_SWAP && !f->attended)
    return "RETRO_GLIDE_AA_DUMP_AT=swap:<n> takes the dump's own READ lock (FIFO writes the "
           "engine's read never made) - only with RETRO_GLIDE_AA_DUMP_ATTENDED=1; lock:<k> reads "
           "inside the engine's own lock";
  if (f->screenshotKey)
    return "FX_GLIDE_SCREENSHOT_KEY is set: it leads to hwcAAReadRegion16 (a BAR remap and "
           "cfgAALfbCtrl READ_EN zeroed on every chip - the state that froze .124)";
  if (f->a0ReadAbort)
    return "FX_GLIDE_A0_READ_ABORT is set: it toggles cfgSliLfbCtrl/cfgAALfbCtrl READ_EN around "
           "every SLI read, config writes the proven reads never made";
  if (f->aafFilter)
    return "an AA resolve filter is asked for (FX_GLIDE_AA_FILTER): an LFB read never meets a "
           "filtered feeder - capture the samples with no filter, read the filtered session's "
           "registers with vcrctl aafilter";
  if (f->recipePresent && f->recipe != 1)
    return "Diag\\SliAAVendorRecipe is not 1: the AA read was proven on the vendor recipe only";
  if (f->windowed)
    return "a windowed context (no exclusive fullscreen, no proven read)";
  if (f->forced32)
    return "a forced-32-bpp context (its read lock is a software copy, not the read)";
  if (f->video2x)
    return "2X video mode (two pixels a clock, >= 1600x1200 here): no bilinear filter, out of "
           "the model, and never read";
  shape = h5AadShape(f->chips, f->pixelSample, f->sli, f->samplesPerChip);
  if (shape == H5AAD_SHAPE_OTHER)
    return "no AA LFB read has run on this SLI/AA shape on .124 (proven: cfg 6, 7, 8 on 4 chips)";
  if (f->bytesPerPixel != 4 && !f->envelopeOff)
    return "16 bpp: outside the proven envelope (32 bpp) - only with "
           "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF=1 (and ATTENDED=1)";
  if (f->bytesPerPixel != 2 && f->bytesPerPixel != 4)
    return "an unknown pixel size";
  if (f->xRes * f->yRes > H5AAD_ENVELOPE_PIXELS && !f->envelopeOff)
    return "larger than 1024x768: outside the proven envelope - only with "
           "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF=1 (and ATTENDED=1)";
  if (f->freeKnown && f->freeMB < f->needMB)
    return "not enough free space on the dump directory's drive";
  return 0;
}

/* MB a process's dumps need on the disk: per dump the read-back, the chip
 * file where the read is a chip's buffer, the headers; + a 16 MB margin */
static __inline unsigned long
h5AadNeedMB(unsigned long xRes, unsigned long yRes, unsigned long bytesPerPixel,
            unsigned long dumps, int chipFile)
{
  unsigned long frame = xRes * yRes * bytesPerPixel;
  unsigned long per = frame * (chipFile ? 2UL : 1UL) + 65536UL;
  return (per * dumps + (1UL << 20) - 1) / (1UL << 20) + 16UL;
}

/* A chip's vidProcCfg, read at the open (outside any lock): an LFB read never
 * meets a running scaler - H or V scaling on (bits 14/15: a resolve filter, or
 * one an earlier process left on a feeder) or the bilinear filter (17:16 = 11).
 * The stock 2x2/4x1 dither-subtract modes (01/10) are no scaler. NULL = none. */
static __inline const char *
h5AadScalerWhyNot(unsigned long vidProcCfg)
{
  if (vidProcCfg & (H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN))
    return "its overlay scaler is on (vidProcCfg bit 14/15: a resolve filter, or one an earlier "
           "process left there)";
  if (((vidProcCfg & H5AAF_VPC_FILTER_MASK) >> H5AAF_VPC_FILTER_SHIFT) == H5AAF_FILTER_BILINEAR)
    return "its overlay filter is bilinear (vidProcCfg 17:16 = 11)";
  return 0;
}

/* ---- 3. the proven AA read controls (the precondition of every read) ---------
 * vcr-kmd's vendor recipe (miniport/vcrmp_sli.c, "ours, vendor recipe") as
 * .124 read it back in the pig loop (minihwc.c), FX_GLIDE_TRACE=2, 2026-09-30
 * (evidence/glidelab/aa_vendor_0930): cfg 7 at 1280x960x32 - cfgAALfbCtrl
 * 0xdf1ee000 on chips 0/1, 0xcf1ee000 on 2/3, cfgAADepthBufferAperture
 * 0x400031ee on all (tileMark 0x031ee000, 64 MB); cfg 6 - 0xdf8f6000 on all
 * four, aperture 0x4f7647f6 (the aux buffer's LFB range); cfg 8 - 0xde3dc000
 * on 0/1 (base = the secondary buffer 0x023dc000), 0x400031ee. A read is
 * taken only while every chip holds exactly the values of its shape. */
#define H5AAD_AALFB_BASE_MASK  0x03fffff0UL   /* bits 25:4, a byte address (vendor recipe) */
#define H5AAD_AALFB_READ_EN    0x10000000UL   /* bit 28 */
#define H5AAD_AALFB_FMT_SHIFT  29
#define H5AAD_AALFB_FMT_MASK   0x60000000UL   /* 30:29 - 0 16 bpp, 1 15 bpp, 2 32 bpp */
#define H5AAD_AALFB_DIV4       0x80000000UL   /* bit 31 */
#define H5AAD_AADEPTH_BEGIN(v) ((v) & 0xffffUL)            /* 4 KB pages */
#define H5AAD_AADEPTH_END(v)   (((v) >> 16) & 0xffffUL)

typedef struct {
  unsigned long chips;
  unsigned long aaLfbCtrl[4];
  unsigned long aaDepth[4];
} h5AadPre;

/* the software side of the precondition (Glide's own buffer layout) */
typedef struct {
  unsigned long tileMark;         /* buffInfo.colBuffStart0[0] - Glide's dwTileMark */
  unsigned long total;            /* h3Mem MB << 20 - dwTotalMemory */
  unsigned long secondary;        /* buffInfo.colBuffStart1[0] - dwaaSecondaryColorBufBegin */
  unsigned long auxLfbStart;      /* buffInfo.lfbBuffAddr0[nColBuffers] - dwaaSecondaryDepthBufBegin */
  unsigned long auxLfbEnd;        /* buffInfo.lfbBuffAddr0End[nColBuffers] */
  unsigned long backStart;        /* buffInfo.colBuffStart0[back] */
  unsigned long backEnd;          /* buffInfo.colBuffEnd0[back] */
  unsigned long bitsPerPixel;     /* 15, 16 or 32 */
} h5AadLayout;

/* NULL when the read controls are exactly the proven state of this shape;
 * else why not, written into why */
static __inline const char *
h5AadPreWhyNot(int shape, const h5AadPre *p, const h5AadLayout *l, char *why, unsigned long size)
{
  unsigned long c, fmt, wantDepth;
  const char *w = 0;
  if (shape == H5AAD_SHAPE_PLAIN)
    return 0;                     /* no multi-chip AA: no AA read controls are involved */
  if (shape == H5AAD_SHAPE_OTHER)
    return "no AA LFB read has run on this shape";
  if (p->chips != 4)
    return "the shape needs 4 chips' read controls";
  fmt = l->bitsPerPixel == 32 ? 2UL : l->bitsPerPixel == 15 ? 1UL : 0UL;
  for (c = 0; c < 4 && !w; c++) {
    const unsigned long v = p->aaLfbCtrl[c], d = p->aaDepth[c];
    const int readEn = (v & H5AAD_AALFB_READ_EN) != 0;
    if (!(v & H5AAD_AALFB_DIV4))
      w = "cfgAALfbCtrl RD_DIVIDE_BY_4 (bit 31) is off";
    else if (((v & H5AAD_AALFB_FMT_MASK) >> H5AAD_AALFB_FMT_SHIFT) != fmt)
      w = "cfgAALfbCtrl's read format (30:29) is not the open's pixel format";
    else if (shape == H5AAD_SHAPE_CFG6) {
      /* every chip reads (the owning pair merges), base = the tile mark, the
       * depth aperture over the aux buffer only */
      wantDepth = ((l->auxLfbEnd >> 12) << 16) | (l->auxLfbStart >> 12);
      if (!readEn)
        w = "cfgAALfbCtrl READ_EN (bit 28) is off on a chip that cfg 6 reads through";
      else if ((v & H5AAD_AALFB_BASE_MASK) != (l->tileMark & H5AAD_AALFB_BASE_MASK))
        w = "cfgAALfbCtrl's base is not the tile mark (colBuffStart0[0])";
      else if (d != wantDepth)
        w = "cfgAADepthBufferAperture is not the aux buffer's range Glide asked for";
    } else {
      /* cfg 7/8: READ_EN on the master pair only - chips 2/3 do not snoop
       * reads - and every tiled buffer reads as depth: chip 0's own data */
      wantDepth = ((l->total >> 12) << 16) | (l->tileMark >> 12);
      if (c < 2 && !readEn)
        w = "cfgAALfbCtrl READ_EN (bit 28) is off on chip 0 or 1 - the state that froze .124";
      else if (c >= 2 && readEn)
        w = "cfgAALfbCtrl READ_EN (bit 28) is on on chip 2 or 3 - not the vendor recipe";
      else if ((v & H5AAD_AALFB_BASE_MASK) !=
               ((shape == H5AAD_SHAPE_CFG7 ? l->tileMark : l->secondary) & H5AAD_AALFB_BASE_MASK))
        w = "cfgAALfbCtrl's base is not the vendor recipe's (the tile mark; at 8x the secondary "
            "buffer)";
      else if (d != wantDepth)
        w = "cfgAADepthBufferAperture is not [tile mark, total memory) - an LFB read would not "
            "be chip 0's own";
      else if (l->backStart < (H5AAD_AADEPTH_BEGIN(d) << 12) ||
               l->backEnd > (H5AAD_AADEPTH_END(d) << 12))
        w = "the back buffer lies outside the depth aperture";
    }
    if (w && why && size > 1) {
      unsigned long n = 0;
      const char *q = w;
      while (*q && n + 9 < size)
        why[n++] = *q++;
      if (n + 9 <= size) {
        why[n++] = ' ';
        why[n++] = '(';
        why[n++] = 'c';
        why[n++] = 'h';
        why[n++] = 'i';
        why[n++] = 'p';
        why[n++] = (char) ('0' + c);
        why[n++] = ')';
      }
      why[n] = '\0';
      return why;
    }
  }
  return w;
}

/* ---- 4. what a dump stands for ------------------------------------------------
 * The stock rows Glide builds from h3defs.h's strings (gpci.c GLIDE_34GETENV:
 * ((signed char) (atof(v) * 16) + 8) & 0x7f), primary entry 2c of chip c:
 *   row 11 (4x):  chip 0 "-0.125"/"-0.375" -> 0x06/0x02, chip 1 "0.125"/"0.375"
 *                 -> 0x0a/0x0e, chip 2 "-0.375"/"0.125" -> 0x02/0x0a, chip 3
 *                 "0.375"/"-0.125" -> 0x0e/0x06 (traced on .124: aaCtrl
 *                 01408106 00c3870a 00418502 01c2830e)
 *   row 10 (2x):  chips 0/2 "-0.250" -> 0x04/0x04, chips 1/3 "0.250" -> 0x0c/0x0c
 * Glide does not flip a stock row for the lower-left origin (only the AAF
 * tables are made per origin). */
static __inline int
h5AadExpectedReg(int layout, unsigned long chip, int lowerLeft, unsigned long *x, unsigned long *y)
{
  static const unsigned long row11[4][2] = { { 0x06, 0x02 }, { 0x0a, 0x0e }, { 0x02, 0x0a },
                                             { 0x0e, 0x06 } };
  static const unsigned long row10[4][2] = { { 0x04, 0x04 }, { 0x0c, 0x0c }, { 0x04, 0x04 },
                                             { 0x0c, 0x0c } };
  h5AafLayoutT l;
  if (chip > 3)
    return 0;
  switch (layout) {
  case H5AAD_AS_STOCK:
    *x = row11[chip][0];
    *y = row11[chip][1];
    return 1;
  case H5AAD_AS_CFG6:
    *x = row10[chip][0];
    *y = row10[chip][1];
    return 1;
  case H5AAD_AS_QX_SHARP:
  case H5AAD_AS_QX_SMOOTH:
    if (!h5AaFilterLayout(4, 4, 1, 1, 1, layout == H5AAD_AS_QX_SHARP ? H5AAF_QX_SHARP : H5AAF_QX_SMOOTH,
                          lowerLeft, &l))
      return 0;
    *x = l.rowX[2 * chip];
    *y = l.rowY[2 * chip];
    return 1;
  }
  return 0;
}

/* a 3.4 aaCtrl field -> the sample's screen position s in 1/16 px (y down):
 * the field is v*16 + 8 (Glide adds half a pixel), the sample sits at -v
 * (Quincunx 1.1's measurement), and with a lower-left origin the screen's y
 * runs against Glide's, so s_y = +v_y there */
static __inline long
h5AadV16(unsigned long reg)
{
  long r = (long) (reg & 0x7fUL);
  if (r >= 64)
    r -= 128;                     /* signed 3.4 */
  return r - 8;
}

static __inline long
h5AadS16(unsigned long reg, int yAxis, int lowerLeft)
{
  const long v = h5AadV16(reg);
  return (yAxis && lowerLeft) ? v : -v;
}

/* the string FX_GLIDE_AA*_OFFSET_* must hold for Glide to write reg (the
 * round tool sets FX_GLIDE_AA4_OFFSET_X0/_Y0 from it): "(reg - 8) / 16" as a
 * decimal with up to 4 places - every value is a multiple of 1/16 */
static __inline void
h5AadRegString(unsigned long reg, char *out)
{
  long v = h5AadV16(reg);
  unsigned long whole, frac, n = 0;
  if (v < 0) {
    out[n++] = '-';
    v = -v;
  }
  whole = (unsigned long) v / 16UL;
  frac = ((unsigned long) v % 16UL) * 625UL;     /* 1/16 = 0.0625 */
  out[n++] = (char) ('0' + whole);
  out[n++] = '.';
  out[n++] = (char) ('0' + frac / 1000UL);
  out[n++] = (char) ('0' + frac / 100UL % 10UL);
  out[n++] = (char) ('0' + frac / 10UL % 10UL);
  out[n++] = (char) ('0' + frac % 10UL);
  out[n] = '\0';
}

#define H5AAD_AS_OK        0    /* chip 0 carries the named sample: the chip file is written */
#define H5AAD_AS_MISMATCH  1    /* it does not: no chip file, the read-back only, said why */
#define H5AAD_AS_NOCHIP    2    /* the read is not one chip's buffer (cfg 6, SLI): no chip file */

/* Is the proven read ONE chip's buffer - chip 0's primary? At cfg 7/8 yes
 * (the vendor's punt), with no SLI and no AA yes; cfg 6 returns the pair's
 * merge and an SLI read assembles every chip's bands: no. */
static __inline int
h5AadReadIsChip0(int shape, unsigned long sli)
{
  return shape == H5AAD_SHAPE_CFG7 || shape == H5AAD_SHAPE_CFG8 ||
         (shape == H5AAD_SHAPE_PLAIN && sli <= 1);
}

/* Does this open's chip 0 hold the sample RETRO_GLIDE_AA_DUMP_AS names?
 * x0/y0 = the aaCtrl fields chip 0 was programmed with (the open's jitter row,
 * entry 0). own:0 always does; a layout's chip c must match exactly. */
static __inline int
h5AadAsCheck(int shape, unsigned long sli, int layout, unsigned long chip, int lowerLeft,
             unsigned long x0, unsigned long y0, unsigned long *wantX, unsigned long *wantY)
{
  *wantX = x0;
  *wantY = y0;
  if (!h5AadReadIsChip0(shape, sli))
    return H5AAD_AS_NOCHIP;
  if (layout == H5AAD_AS_OWN)
    return H5AAD_AS_OK;
  if (shape != H5AAD_SHAPE_CFG7)
    return H5AAD_AS_MISMATCH;     /* a permutation capture is a cfg 7 session */
  if (!h5AadExpectedReg(layout, chip, lowerLeft, wantX, wantY))
    return H5AAD_AS_MISMATCH;
  return ((x0 & 0x7fUL) == *wantX && (y0 & 0x7fUL) == *wantY) ? H5AAD_AS_OK : H5AAD_AS_MISMATCH;
}

/* ---- 5. the copy --------------------------------------------------------------
 * Exactly the loads our ICD's glReadPixels makes (fxdd.c fxDDReadPixels8888 /
 * 565): one load of the pixel's size per pixel, memory rows from the bottom
 * (H-1) to the top (0), left to right in a row. The file is written top-down
 * (file row 0 = memory row 0 = the top scan line of an UPPER_LEFT lock), the
 * pixel's bytes as they were read (little-endian: 0xAARRGGBB -> B, G, R, A). */
#ifndef H5AAD_LOAD32
#define H5AAD_LOAD32(p) (*(const volatile unsigned int *) (p))
#endif
#ifndef H5AAD_LOAD16
#define H5AAD_LOAD16(p) (*(const volatile unsigned short *) (p))
#endif

static __inline void
h5AadCopy(const unsigned char *src, unsigned long strideBytes, unsigned long w, unsigned long h,
          unsigned long bytesPerPixel, unsigned char *dst)
{
  unsigned long row, col, i;
  for (i = 0; i < h; i++) {
    const unsigned char *s;
    unsigned char *d;
    row = h - 1 - i;
    s = src + row * strideBytes;
    d = dst + row * w * bytesPerPixel;
    if (bytesPerPixel == 4) {
      for (col = 0; col < w; col++) {
        const unsigned int v = H5AAD_LOAD32(s + col * 4);
        d[col * 4 + 0] = (unsigned char) (v & 0xff);
        d[col * 4 + 1] = (unsigned char) ((v >> 8) & 0xff);
        d[col * 4 + 2] = (unsigned char) ((v >> 16) & 0xff);
        d[col * 4 + 3] = (unsigned char) ((v >> 24) & 0xff);
      }
    } else {
      for (col = 0; col < w; col++) {
        const unsigned short v = H5AAD_LOAD16(s + col * 2);
        d[col * 2 + 0] = (unsigned char) (v & 0xff);
        d[col * 2 + 1] = (unsigned char) ((v >> 8) & 0xff);
      }
    }
  }
}

/* ---- 6. names, CRC-32, the JSON headers ------------------------------------------ */

/* "<dir>\f<frame>_<what><ext>" into out (size >= 300); what = "chip0",
 * "glide_readback", "regs" */
static __inline void
h5AadName(char *out, unsigned long size, const char *dir, unsigned long frame, const char *what,
          const char *ext)
{
  unsigned long n = 0, i;
  char num[12];
  int k = 0;
  for (i = 0; dir[i] && n + 1 < size; i++)
    out[n++] = dir[i];
  if (n && out[n - 1] != '\\' && out[n - 1] != '/' && n + 1 < size)
    out[n++] = '\\';
  if (n + 1 < size)
    out[n++] = 'f';
  do {
    num[k++] = (char) ('0' + frame % 10UL);
    frame /= 10UL;
  } while (frame && k < (int) sizeof num);
  while (k > 0 && n + 1 < size)
    out[n++] = num[--k];
  if (n + 1 < size)
    out[n++] = '_';
  for (i = 0; what[i] && n + 1 < size; i++)
    out[n++] = what[i];
  for (i = 0; ext[i] && n + 1 < size; i++)
    out[n++] = ext[i];
  out[n] = '\0';
}

/* the standard reflected CRC-32 (zlib's crc32, IEEE 802.3), chainable */
static __inline unsigned int
h5AadCrc32(unsigned int crc, const unsigned char *p, unsigned long n)
{
  static unsigned int table[256];
  static int ready;
  unsigned int c;
  if (!ready) {
    unsigned int i, k;
    for (i = 0; i < 256; i++) {
      c = i;
      for (k = 0; k < 8; k++)
        c = (c & 1U) ? 0xEDB88320U ^ (c >> 1) : c >> 1;
      table[i] = c;
    }
    ready = 1;
  }
  c = crc ^ 0xFFFFFFFFU;
  while (n--)
    c = table[(c ^ *p++) & 0xffU] ^ (c >> 8);
  return c ^ 0xFFFFFFFFU;
}

/* A small JSON writer: no C library, no heap. Every value goes through it, so
 * a header is always well-formed (a string is escaped; an overflow is
 * recorded and the file is not written as if whole). */
#define H5AAD_JS_DEPTH 8
typedef struct {
  char          *buf;
  unsigned long  cap, len;
  int            overflow;
  int            depth;
  unsigned char  first[H5AAD_JS_DEPTH];
} h5AadJs;

static __inline void
h5AadJsInit(h5AadJs *j, char *buf, unsigned long cap)
{
  j->buf = buf;
  j->cap = cap;
  j->len = 0;
  j->overflow = 0;
  j->depth = 0;
  j->first[0] = 1;
  if (cap)
    buf[0] = '\0';
}

static __inline void
h5AadJsC(h5AadJs *j, char c)
{
  if (j->len + 1 < j->cap) {
    j->buf[j->len++] = c;
    j->buf[j->len] = '\0';
  } else
    j->overflow = 1;
}

static __inline void
h5AadJsRaw(h5AadJs *j, const char *s)
{
  while (*s)
    h5AadJsC(j, *s++);
}

static __inline void
h5AadJsQuoted(h5AadJs *j, const char *s)
{
  static const char hex[] = "0123456789abcdef";
  h5AadJsC(j, '"');
  for (; s && *s; s++) {
    unsigned char c = (unsigned char) *s;
    if (c == '"' || c == '\\') {
      h5AadJsC(j, '\\');
      h5AadJsC(j, (char) c);
    } else if (c < 0x20 || c >= 0x7f) {
      h5AadJsRaw(j, "\\u00");
      h5AadJsC(j, hex[c >> 4]);
      h5AadJsC(j, hex[c & 15]);
    } else
      h5AadJsC(j, (char) c);
  }
  h5AadJsC(j, '"');
}

/* the separator and the key of the next member ("key": in an object; key 0 in an array) */
static __inline void
h5AadJsKey(h5AadJs *j, const char *key)
{
  if (!j->first[j->depth])
    h5AadJsC(j, ',');
  j->first[j->depth] = 0;
  if (key) {
    h5AadJsQuoted(j, key);
    h5AadJsC(j, ':');
  }
}

static __inline void
h5AadJsOpen(h5AadJs *j, const char *key, char bracket)
{
  if (j->len || j->depth)
    h5AadJsKey(j, key);
  h5AadJsC(j, bracket);
  if (j->depth + 1 < H5AAD_JS_DEPTH)
    j->depth++;
  else
    j->overflow = 1;
  j->first[j->depth] = 1;
}

static __inline void
h5AadJsClose(h5AadJs *j, char bracket)
{
  h5AadJsC(j, bracket);
  if (j->depth > 0)
    j->depth--;
}

static __inline void
h5AadJsUnum(h5AadJs *j, unsigned long v)
{
  char d[24];
  int k = 0;
  do {
    d[k++] = (char) ('0' + v % 10UL);
    v /= 10UL;
  } while (v && k < (int) sizeof d);
  while (k > 0)
    h5AadJsC(j, d[--k]);
}

static __inline void
h5AadJsU(h5AadJs *j, const char *key, unsigned long v)
{
  h5AadJsKey(j, key);
  h5AadJsUnum(j, v);
}

static __inline void
h5AadJsI(h5AadJs *j, const char *key, long v)
{
  h5AadJsKey(j, key);
  if (v < 0) {
    h5AadJsC(j, '-');
    h5AadJsUnum(j, (unsigned long) (-(v + 1)) + 1UL);
  } else
    h5AadJsUnum(j, (unsigned long) v);
}

/* a register as a JSON string "0x%08x" (JSON numbers lose nothing here, but a
 * hex string reads against the spec) */
static __inline void
h5AadJsX(h5AadJs *j, const char *key, unsigned long v)
{
  static const char hex[] = "0123456789abcdef";
  int i;
  h5AadJsKey(j, key);
  h5AadJsRaw(j, "\"0x");
  for (i = 7; i >= 0; i--)
    h5AadJsC(j, hex[(v >> (i * 4)) & 15UL]);
  h5AadJsC(j, '"');
}

static __inline void
h5AadJsS(h5AadJs *j, const char *key, const char *s)
{
  h5AadJsKey(j, key);
  if (s)
    h5AadJsQuoted(j, s);
  else
    h5AadJsRaw(j, "null");
}

static __inline void
h5AadJsB(h5AadJs *j, const char *key, int b)
{
  h5AadJsKey(j, key);
  h5AadJsRaw(j, b ? "true" : "false");
}

#endif /* H5AADUMP_H_INCLUDED */
