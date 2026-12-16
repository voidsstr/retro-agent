/*
** h5aafilter.h - [retro3dfx AAF] the anti-aliasing RESOLVE filters of the h5
** (VSA-100) Glide - Quincunx "sharper" / "smoother", and the 8-rooks 8x table -
** as pure functions: no Win32, no Glide types, no hardware access. minihwc/
** hwcaaf.c (the scaler writes) and glide3/src/gaaf.c (the jitter row) call
** these, and the retro-agent native test tests/native/test_h5_aafilter.c
** includes this very file (or its byte-identical pin h5aafilter_pin.h), so the
** test runs the code the DLL runs.
**
** WHAT (research voodoo-cleanroom/docs/research/doom3-v5/r08-quincunx-aa.md,
** sections 3, 7.1, 7.3, 7.4 and 9). The VSA-100's video merge only adds
** equal-weight samples of the SAME pixel. The one cross-pixel filter is a
** chip's overlay scaler: run at 1:1 in bilinear mode with a start phase of
** half a pixel, it outputs the mean of the 2x2 block of that chip's own
** samples around each pixel. A chip whose sample sits on the pixel's
** top-left corner then contributes the mean of the 4 corners:
**   2 chips (V5 5500, SSTH3_SLI_AA_CONFIGURATION 3, digital merge)
**     qx_sharp   chip 0 point at the centre, chip 1 filtered on the corner:
**                1/2 centre + 1/8 x 4 corners - NVIDIA's Quincunx kernel
**     qx_smooth  both chips filtered, recentred: a 4-tap box per axis
**   4 chips (V5 6000, cfg 7: 4x, no SLI, one full sample per chip; feeders
**   1 -> 0 and 3 -> 2 digital, chips 0 and 2 summed in analog)
**     qx_sharp   "Q4 sharper": 4x rotated-grid jitter, feeder chip 1 filtered
**     qx_smooth  "Q4 smoother": feeder chips 1 and 3 filtered
** Only FEEDER chips are ever filtered on 4 chips: chips 0 and 2 drive the
** analog sum, and vidOverlayDudx means "pixels before the hsync driver
** switches" on a chip in enhanced video (r08 section 7.3, risk 3).
** Every other layout is refused (cfg 6 is banded SLI: a vertical filter would
** read another band's line at every band boundary; 8x already fetches two
** buffers per chip). The filter adds no fill: it reads a second line at
** scan-out (Quincunx 1.1 on a 5500, Quake III 1024x768x32: sharper -3.5 %,
** smoother -10 % against stock 2x; 0 at 16 bpp).
** FX_GLIDE_AA8_ROOKS=1 is jitter only: cfg 8's samples on an 8-rooks pattern
** (8 distinct phases per axis instead of 6; r08 7.4).
**
** CREDIT: the scaler recipe - a 1:1 DDA step of 0xFFFFF (1.0 does not fit the
** 0.20 field), a start phase of 0x40000 + extent/2 in 0.19, filter mode 3 with
** H+V scaling, slave registers written after the master's last video write,
** read back and rolled back on a mismatch - and the corner jitter with its Y
** flip for a lower-left origin are Quincunx 1.1, a GPL Glide patch for the
** Voodoo5 5500 (github.com/mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500
** @ 13d24aa: _grQuincunxSetup / _grQuincunxRestoreJitter, hwcQuincunxApply /
** hwcQuincunxRestore), measured there on hardware. Ported under the same 3dfx
** Glide GPL. The 4-chip tables, the 8-rooks table and the LOD table are r08's.
**
** CONVENTIONS (r08 section 7):
**   s  a sample's position in 1/16 px, screen space (y DOWN), relative to the
**      pixel's no-AA sample point;
**   v  Glide's jitter string (FX_GLIDE_AA*_OFFSET_*) in 1/16 px: a VERTEX
**      offset, so v = -s (measured by Quincunx 1.1 on a 5500); with a
**      lower-left origin (MesaFX) the screen's y runs the other way, so
**      v_y = +s_y;
**   reg the aaCtrl 3.4 field Glide writes: (v + 8) & 0x7f in 1/16 units -
**      gpci.c GLIDE_34GETENV's ((signed char)(atof(v) * 16) + 8) & 0x7f.
** A filtered layer's taps sit at s + {0, 16}^2 (Quincunx 1.1's orientation).
**
** Sections 1-3 only DECIDE. Section 4 is the write/read-back/restore
** sequence, run over a register accessor (the DLL passes the chips' MMIO
** pages, the native test a mock board): nothing here touches hardware itself,
** and the sequence refuses - and logs - before its first write whenever a
** check says no.
*/
#ifndef H5AAFILTER_H_INCLUDED
#define H5AAFILTER_H_INCLUDED

#include <stdio.h>      /* (_)snprintf for the sequence's log lines */

/* ---- 0. register fields the decisions use (h3defs.h names; hwcaaf.c checks
 * at compile time that each equals its SST_* twin) ------------------------- */
#define H5AAF_VPC_VIDEO_PROCESSOR_EN 0x00000001UL   /* SST_VIDEO_PROCESSOR_EN */
#define H5AAF_VPC_STEREO_EN          0x00000004UL   /* SST_OVERLAY_STEREO_EN */
#define H5AAF_VPC_INTERLACED_EN      0x00000008UL   /* SST_INTERLACED_EN */
#define H5AAF_VPC_HALF_MODE          0x00000010UL   /* SST_HALF_MODE */
#define H5AAF_VPC_CHROMA_EN          0x00000020UL   /* SST_CHROMA_EN */
#define H5AAF_VPC_OVERLAY_EN         0x00000100UL   /* SST_OVERLAY_EN */
#define H5AAF_VPC_HSCALE_EN          0x00004000UL   /* SST_OVERLAY_HORIZ_SCALE_EN */
#define H5AAF_VPC_VSCALE_EN          0x00008000UL   /* SST_OVERLAY_VERT_SCALE_EN */
#define H5AAF_VPC_FILTER_SHIFT       16             /* SST_OVERLAY_FILTER_MODE_SHIFT */
#define H5AAF_VPC_FILTER_MASK        0x00030000UL   /* SST_OVERLAY_FILTER_MODE */
#define H5AAF_FILTER_POINT           0UL            /* SST_OVERLAY_FILTER_POINT >> shift */
#define H5AAF_FILTER_BILINEAR        3UL            /* SST_OVERLAY_FILTER_BILINEAR >> shift */
#define H5AAF_VPC_PIXFMT_MASK        0x00E00000UL   /* SST_OVERLAY_PIXEL_FORMAT */
#define H5AAF_VPC_OVERLAY_TILED      0x02000000UL   /* SST_OVERLAY_TILED_EN */
#define H5AAF_VPC_2X_MODE            0x04000000UL   /* SST_VIDEO_2X_MODE_EN */
#define H5AAF_VPC_SCALER_BITS        (H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN | H5AAF_VPC_FILTER_MASK)
#define H5AAF_DELTA                  0x000FFFFFUL   /* SST_OVERLAY_DELTA: vidOverlayDudx/Dvdy, 0.20 */
#define H5AAF_DELTA_OFFSET           0x0007FFFFUL   /* SST_OVERLAY_DELTA_OFFSET: the start phases, 0.19 */
#define H5AAF_SCREEN_W(sz)           ((sz) & 0xFFFUL)          /* SST_VIDEO_SCREEN_WIDTH */
#define H5AAF_SCREEN_H(sz)           (((sz) >> 12) & 0xFFFUL)  /* SST_VIDEO_SCREEN_HEIGHT */
#define H5AAF_COORD_X(c)             ((c) & 0xFFFUL)           /* SST_OVERLAY_X */
#define H5AAF_COORD_Y(c)             (((c) >> 12) & 0xFFFUL)   /* SST_OVERLAY_Y */
#define H5AAF_AACTRL_AA_ENABLE       0x10000000UL   /* SST_AA_CONTROL_AA_ENABLE */
#define H5AAF_AACTRL_DISABLE_FIRST   0x40000000UL   /* SST_AA_CONTROL_AA_DISABLE_FIRST */

/* Quincunx 1.1's two constants: 1.0 does not fit the 0.20 step, so the step is
 * 1 - 2^-20, and the start phase is one half plus extent/2 in 0.19, which
 * keeps the fraction in [0.5, 0.5 + 2^-10] across a line instead of letting
 * the 2^-20-per-pixel shortfall pull it under a half. */
#define H5AAF_DDA_STEP               0x000FFFFFUL
#define H5AAF_HALF_PHASE             0x00040000UL

/* ---- 1. the switches (pure parsers; hwcaaf.c reads them with hwcGetenv:
 * the environment, then HKCU, then HKLM's glide key) ----------------------- */
#define H5AAF_STOCK      0      /* FX_GLIDE_AA_FILTER absent: 3dfx's box merge, no scaler write */
#define H5AAF_QX_SHARP   1      /* "qx_sharp" */
#define H5AAF_QX_SMOOTH  2      /* "qx_smooth" */

#define H5AAF_LOD_NONE   0      /* FX_GLIDE_AA_LOD_BIAS absent / "0" / "off" */
#define H5AAF_LOD_AUTO   1      /* "auto": section 9's value for the mode that ran */
#define H5AAF_LOD_NUMBER 2      /* a number in [-2, 0] */

#define H5AAF_KIND_POINT    0   /* the chip's samples reach the merge as they are */
#define H5AAF_KIND_BILINEAR 1   /* the chip's overlay scaler averages a 2x2 block */

/* "" and NULL are the same: unset. Blanks around a word are ignored, case is not. */
static __inline int
h5AafUnset(const char *s)
{
  if (!s)
    return 1;
  while (*s == ' ' || *s == '\t')
    s++;
  return *s == '\0';
}

static __inline int
h5AafWord(const char *s, const char *w)
{
  const char *e;
  if (!s)
    return 0;
  while (*s == ' ' || *s == '\t')
    s++;
  for (e = s; *e; e++)
    ;
  while (e > s && (e[-1] == ' ' || e[-1] == '\t'))
    e--;
  for (; s < e && *w; s++, w++) {
    char a = *s, b = *w;
    if (a >= 'A' && a <= 'Z') a = (char) (a - 'A' + 'a');
    if (b >= 'A' && b <= 'Z') b = (char) (b - 'A' + 'a');
    if (a != b)
      return 0;
  }
  return s == e && *w == '\0';
}

static __inline int
h5AafOffWord(const char *s)
{
  return h5AafWord(s, "0") || h5AafWord(s, "off") || h5AafWord(s, "no") ||
         h5AafWord(s, "false");
}

static __inline int
h5AafOnWord(const char *s)
{
  return h5AafWord(s, "1") || h5AafWord(s, "on") || h5AafWord(s, "yes") ||
         h5AafWord(s, "true");
}

/* FX_GLIDE_AA_FILTER. *known = 0 for a value that is none of these words: the
 * stock merge applies and hwcaaf.c logs the word it did not know. */
static __inline int
h5AafFilterParse(const char *s, int *known)
{
  int k = 1, f = H5AAF_STOCK;
  if (h5AafUnset(s) || h5AafOffWord(s) || h5AafWord(s, "stock") || h5AafWord(s, "box"))
    f = H5AAF_STOCK;
  else if (h5AafWord(s, "qx_sharp"))
    f = H5AAF_QX_SHARP;
  else if (h5AafWord(s, "qx_smooth"))
    f = H5AAF_QX_SMOOTH;
  else
    k = 0;
  if (known)
    *known = k;
  return f;
}

/* A number of the form [-+]digits[.digits], in quarter steps, without the C
 * library's float parsing (the DLL imports no strtod). The value is rounded to
 * the nearest quarter, a half away from zero. Returns 1 when s is such a
 * number (then *quarters is set), 0 otherwise. Fractions past 4 digits are
 * ignored, and an integer part stops growing at 4 digits (every caller clamps
 * far below that; a 32-bit long must not overflow below). */
static __inline int
h5AafQuarters(const char *s, long *quarters)
{
  long ip = 0, fp = 0, scale = 1, v;
  int neg = 0, digits = 0, i;
  if (!s)
    return 0;
  while (*s == ' ' || *s == '\t')
    s++;
  if (*s == '-' || *s == '+')
    neg = *s++ == '-';
  for (; *s >= '0' && *s <= '9'; s++, digits++)
    if (ip < 1000L)
      ip = ip * 10 + (*s - '0');
  if (*s == '.') {
    s++;
    for (i = 0; *s >= '0' && *s <= '9'; s++, digits++, i++)
      if (i < 4) {
        fp = fp * 10 + (*s - '0');
        scale *= 10;
      }
  }
  while (*s == ' ' || *s == '\t')
    s++;
  if (!digits || *s)
    return 0;
  /* value * 4 in units of 1/scale, rounded half away from zero */
  v = ip * 4 * scale + fp * 4;
  v = (v + scale / 2) / scale;
  *quarters = neg ? -v : v;
  return 1;
}

/* FX_GLIDE_AA_LOD_BIAS: the texture LOD bias added while a context renders
 * with more than one sample (r08 section 9; the same range as the ICD's
 * RETROGL_AA_LOD_BIAS, fxdoom3.h fxaalb_bias):
 *   unset / "0" / "off" = none;  "auto" = the mode's own value (h5AafLodAuto);
 *   a number            = that bias in quarter steps, clamped to [-2, 0];
 *   a positive number or anything else is unknown (= none, *known = 0). */
static __inline int
h5AafLodParse(const char *s, int *known, long *quarters)
{
  int k = 1, mode = H5AAF_LOD_NONE;
  long q = 0;
  if (h5AafUnset(s) || h5AafOffWord(s) || h5AafWord(s, "none"))
    mode = H5AAF_LOD_NONE;
  else if (h5AafWord(s, "auto"))
    mode = H5AAF_LOD_AUTO;
  else if (h5AafQuarters(s, &q) && q <= 0) {
    if (q < -8)
      q = -8;
    mode = q ? H5AAF_LOD_NUMBER : H5AAF_LOD_NONE;
  } else {
    k = 0;
    q = 0;
  }
  if (known)
    *known = k;
  if (quarters)
    *quarters = mode == H5AAF_LOD_NUMBER ? q : 0;
  return mode;
}

/* An on/off switch (FX_GLIDE_AA8_ROOKS, FX_GLIDE_AA_FILTER_PULSE): unset gives
 * def, anything that is not an on or off word is unknown (= def). */
static __inline int
h5AafOnOff(const char *s, int def, int *known)
{
  int k = 1, v = def;
  if (h5AafUnset(s))
    v = def;
  else if (h5AafOnWord(s))
    v = 1;
  else if (h5AafOffWord(s))
    v = 0;
  else
    k = 0;
  if (known)
    *known = k;
  return v;
}

/* FX_GLIDE_AA_FILTER_MODE (diagnostic): the filtered chips' filter mode.
 * unset / "bilinear" = 3 (the resolve); "point" = 0 - the jitter alone, no
 * averaging: Quincunx 1.1's "sharper with a point filter" A/B, which isolates
 * the cost of the second line the filter reads. */
static __inline unsigned long
h5AafFilterModeParse(const char *s, int *known)
{
  int k = 1;
  unsigned long m = H5AAF_FILTER_BILINEAR;
  if (h5AafUnset(s) || h5AafWord(s, "bilinear") || h5AafWord(s, "3"))
    m = H5AAF_FILTER_BILINEAR;
  else if (h5AafWord(s, "point") || h5AafWord(s, "0"))
    m = H5AAF_FILTER_POINT;
  else
    k = 0;
  if (known)
    *known = k;
  return m;
}

/* An unsigned number, decimal or 0x-hex (FX_GLIDE_AA_FILTER_PHASE_X/_Y,
 * FX_GLIDE_AA_FILTER_THOLD). Returns 1 and *v when s is one, 0 otherwise. */
static __inline int
h5AafUnsigned(const char *s, unsigned long *v)
{
  unsigned long r = 0;
  int hex = 0, digits = 0;
  if (!s)
    return 0;
  while (*s == ' ' || *s == '\t')
    s++;
  if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
    hex = 1;
    s += 2;
  }
  for (;; s++) {
    int d;
    if (*s >= '0' && *s <= '9') d = *s - '0';
    else if (hex && *s >= 'a' && *s <= 'f') d = *s - 'a' + 10;
    else if (hex && *s >= 'A' && *s <= 'F') d = *s - 'A' + 10;
    else break;
    if (r > 0x0FFFFFFFUL)
      return 0;
    r = r * (hex ? 16UL : 10UL) + (unsigned long) d;
    digits++;
  }
  while (*s == ' ' || *s == '\t')
    s++;
  if (!digits || *s)
    return 0;
  *v = r;
  return 1;
}

/* FX_GLIDE_AA_FILTER_THOLD (diagnostic): the filtered chips' vidPixelBufThold.
 * unset = leave the value the kernel wrote (vcr-kmd: 0x10410, the vendor's
 * slave value, i.e. 16 per pixel buffer); "master" = the master's (Glide's 32,
 * or SSTVB_PIXTHOLD); 0..63 = that threshold in all three buffers.
 * Quincunx 1.1 measured 16 slower than 32/48 with the filter on, and 56
 * corrupting the image. Returns -1 (leave), -2 (master) or the threshold. */
#define H5AAF_THOLD_LEAVE  (-1L)
#define H5AAF_THOLD_MASTER (-2L)
static __inline long
h5AafTholdParse(const char *s, int *known)
{
  unsigned long v;
  int k = 1;
  long t = H5AAF_THOLD_LEAVE;
  if (h5AafUnset(s))
    t = H5AAF_THOLD_LEAVE;
  else if (h5AafWord(s, "master"))
    t = H5AAF_THOLD_MASTER;
  else if (h5AafUnsigned(s, &v) && v <= 63UL)
    t = (long) v;
  else
    k = 0;
  if (known)
    *known = k;
  return t;
}

/* the vidPixelBufThold word for one threshold: the same in all three buffers */
static __inline unsigned long
h5AafTholdWord(unsigned long t)
{
  t &= 0x3fUL;
  return t | (t << 6) | (t << 12);
}

/* The kill switch: HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag, DWORD
 * AaFilter. 0 = every filter and table refused, no scaler write; absent or
 * non-zero = allowed (the filter is opt-in through FX_GLIDE_AA_FILTER anyway).
 * Read at every open, as the kernel reads SliAA at every request.
 *
 * The read has THREE outcomes (094g final review, 2026-12-16): ABSENT - the
 * key or the value is not there (Win32 2/3, file/path not found); a DWORD - a
 * 4-byte REG_DWORD; UNREADABLE - there but anything else (`reg add ... /d 0`
 * without /t stores the STRING "0"; REG_BINARY, a QWORD), or a read that
 * failed with any other error. UNREADABLE KILLS: a safety switch that is set
 * but cannot be read fails closed and says so. Before, everything but an exact
 * 4-byte REG_DWORD read as absent - the filter ran, and the open line said
 * "Diag\AaFilter=(absent)0". openErr/queryErr are RegOpenKeyA's and
 * RegQueryValueExA's results (queryErr 0 when the open failed), type and size
 * the query's. ABSENT = 0 and DWORD = 1, as the "present" flag they replace. */
#define H5AAF_DIAG_ABSENT     0
#define H5AAF_DIAG_DWORD      1
#define H5AAF_DIAG_UNREADABLE 2

static __inline int
h5AafDiagState(long openErr, long queryErr, unsigned long type, unsigned long size)
{
  if (openErr == 2L || openErr == 3L)   /* ERROR_FILE_NOT_FOUND, ERROR_PATH_NOT_FOUND */
    return H5AAF_DIAG_ABSENT;
  if (openErr != 0L)
    return H5AAF_DIAG_UNREADABLE;
  if (queryErr == 2L)                   /* the key is there, the value is not */
    return H5AAF_DIAG_ABSENT;
  return (queryErr == 0L && type == 4UL /* REG_DWORD */ && size == 4UL)
         ? H5AAF_DIAG_DWORD : H5AAF_DIAG_UNREADABLE;
}

static __inline int
h5AafKilled(int state, unsigned long value)
{
  return state == H5AAF_DIAG_UNREADABLE || (state == H5AAF_DIAG_DWORD && value == 0);
}

/* ---- 2. the per-board layout ------------------------------------------------ */
typedef struct {
  const char   *name;           /* the mode, for the log */
  const char   *why;            /* NULL when covered; else why it is refused */
  unsigned long chips;          /* the board's chips */
  unsigned long samples;        /* the samples tabulated: one per chip, or 8 */
  unsigned long filterMask;     /* bit c: chip c's overlay scaler runs bilinear at half phase */
  int           kind[8];        /* per sample: H5AAF_KIND_* */
  long          sx[8], sy[8];   /* the sample positions, 1/16 px, screen space (y down) */
  long          vx[8], vy[8];   /* Glide's jitter strings, 1/16 px (v = -s; v_y = +s_y lower-left) */
  unsigned long rowX[8], rowY[8]; /* the aaCtrl 3.4 fields in _grAAOffsetValue's row order */
  long          lodAuto;        /* FX_GLIDE_AA_LOD_BIAS=auto for this layout, quarter steps */
} h5AafLayoutT;

/* Glide's 3.4 encoding of a jitter string given in 1/16 px */
static __inline unsigned long
h5AafReg(long v16)
{
  return (unsigned long) (v16 + 8) & 0x7fUL;
}

/* Fill v, reg and the row from s. _grAAOffsetValue gives chip c the entries
 * 2c (primary) and 2c+1 (secondary), modulo 8. One sample per chip: both of a
 * chip's entries carry its sample (the secondary is never enabled: no
 * secondary buffer). Eight samples: entry i = sample i. */
static __inline void
h5AafFillRow(h5AafLayoutT *l, int lowerLeft)
{
  unsigned long i, src;
  for (i = 0; i < l->samples; i++) {
    l->vx[i] = -l->sx[i];
    l->vy[i] = lowerLeft ? l->sy[i] : -l->sy[i];
  }
  for (i = 0; i < 8; i++) {
    src = l->samples == 8 ? i : (i >> 1) % l->chips;
    l->rowX[i] = h5AafReg(l->vx[src]);
    l->rowY[i] = h5AafReg(l->vy[src]);
  }
}

static __inline void
h5AafLayoutClear(h5AafLayoutT *l)
{
  unsigned long i;
  l->name = "stock";
  l->why = 0;
  l->chips = l->samples = l->filterMask = 0;
  l->lodAuto = 0;
  for (i = 0; i < 8; i++) {
    l->kind[i] = H5AAF_KIND_POINT;
    l->sx[i] = l->sy[i] = l->vx[i] = l->vy[i] = 0;
    l->rowX[i] = l->rowY[i] = 0;
  }
}

/* r08 sections 7.1 and 7.3, s in 1/16 px. Returns 1 when (chips, samples,
 * sli, samplesPerChip, analog) is a layout the tables cover - 2 chips at cfg 3
 * (2 samples, no SLI, one sample per chip, the digital merge) or 4 chips at
 * cfg 7 (4 samples, no SLI, one sample per chip, analog pairs) - and filter is
 * qx_sharp or qx_smooth; else 0 with l->why. */
static __inline int
h5AaFilterLayout(unsigned long chips, unsigned long samples, unsigned long sli,
                 unsigned long samplesPerChip, unsigned long analog, int filter,
                 int lowerLeft, h5AafLayoutT *l)
{
  /*                            kind              sx   sy          chip */
  static const long qx2Sharp[2][3]  = { { H5AAF_KIND_POINT,      0,   0 },   /* 0 centre */
                                        { H5AAF_KIND_BILINEAR,  -8,  -8 } }; /* 1 corner */
  static const long qx2Smooth[2][3] = { { H5AAF_KIND_BILINEAR,  -4,  -4 },   /* recentred: */
                                        { H5AAF_KIND_BILINEAR, -12, -12 } }; /* taps 1/2 px apart */
  static const long q4Sharp[4][3]   = { { H5AAF_KIND_POINT,     -4,   0 },
                                        { H5AAF_KIND_BILINEAR,  -8,  -8 },   /* feeder -> chip 0 */
                                        { H5AAF_KIND_POINT,      0,   4 },
                                        { H5AAF_KIND_POINT,      4,  -4 } };
  static const long q4Smooth[4][3]  = { { H5AAF_KIND_POINT,     -2,   2 },
                                        { H5AAF_KIND_BILINEAR, -10, -10 },   /* feeder -> chip 0 */
                                        { H5AAF_KIND_POINT,      2,  -2 },
                                        { H5AAF_KIND_BILINEAR,  -6,  -6 } }; /* feeder -> chip 2 */
  const long (*t)[3] = 0;
  unsigned long i;

  h5AafLayoutClear(l);
  l->chips = chips;
  if (filter != H5AAF_QX_SHARP && filter != H5AAF_QX_SMOOTH) {
    l->why = "FX_GLIDE_AA_FILTER asks for no resolve filter (the stock box merge)";
    return 0;
  }
  if (samples <= 1) {
    l->why = "this open renders no anti-aliasing (1 sample) - a resolve filter needs "
             "SSTH3_SLI_AA_CONFIGURATION 7 on 4 chips or 3 on 2 chips";
    return 0;
  }
  if (chips == 4 && samples == 2) {
    l->why = "4 chips with 2 samples is banded SLI (cfg 6): a vertical filter would read "
             "the other band's line at every band boundary - on 4 chips only 4x (cfg 7) is covered";
    return 0;
  }
  if (chips == 4 && samples == 8) {
    l->why = "8 samples fetch two buffers per chip and a filter would be a third stream "
             "(r08 7.4) - on 4 chips only 4x (cfg 7) is covered; FX_GLIDE_AA8_ROOKS is "
             "the 8x option";
    return 0;
  }
  if (chips == 2 && samples != 2) {
    l->why = "2 chips with more than 2 samples hold two samples per chip - on 2 chips only "
             "2x (cfg 3) is covered";
    return 0;
  }
  if (chips != 2 && chips != 4) {
    l->why = chips == 1 ? "one chip has no partner stream to merge a filtered sample with"
                        : "the tables cover boards of 2 and 4 chips";
    return 0;
  }
  if (samples != chips || sli != 1 || samplesPerChip != 1) {
    l->why = "the tables cover one sample per chip without SLI (cfg 3 / cfg 7); this open "
             "has SLI or two samples per chip (FX_GLIDE_AA_SAMPLE / old-AA layouts)";
    return 0;
  }
  if (chips == 2 && analog) {
    l->why = "2 chips with analog SLI output - only the digital merge (Quincunx 1.1's) is covered";
    return 0;
  }
  if (chips == 4 && !analog) {
    l->why = "4 chips without the analog pair sum - not cfg 7's video mux";
    return 0;
  }

  if (chips == 2) {
    t = filter == H5AAF_QX_SHARP ? qx2Sharp : qx2Smooth;
    l->name = filter == H5AAF_QX_SHARP ? "Quincunx sharper (2 chips, cfg 3)"
                                       : "Quincunx smoother (2 chips, cfg 3)";
    l->lodAuto = -2;            /* -0.5: the aliasing-safe limit for 2 samples */
  } else {
    t = filter == H5AAF_QX_SHARP ? q4Sharp : q4Smooth;
    l->name = filter == H5AAF_QX_SHARP ? "Q4 sharper (4 chips, cfg 7, chip 1 filtered)"
                                       : "Q4 smoother (4 chips, cfg 7, chips 1 and 3 filtered)";
    l->lodAuto = filter == H5AAF_QX_SHARP ? -3 : -4;    /* -0.75 / -1.0 */
  }
  l->samples = chips;
  for (i = 0; i < chips; i++) {
    l->kind[i] = (int) t[i][0];
    l->sx[i] = t[i][1];
    l->sy[i] = t[i][2];
    if (l->kind[i] == H5AAF_KIND_BILINEAR)
      l->filterMask |= 1UL << i;
  }
  h5AafFillRow(l, lowerLeft);
  return 1;
}

/* r08 section 7.4: cfg 8 (4 chips, 8 samples, two per chip, no SLI, analog)
 * on an 8-rooks pattern balanced on both diagonals. Jitter only - no scaler
 * write. Sample i is row entry i: chip c's primary 2c, secondary 2c+1. */
static __inline int
h5Aa8RooksLayout(unsigned long chips, unsigned long samples, unsigned long sli,
                 unsigned long samplesPerChip, unsigned long analog, int lowerLeft,
                 h5AafLayoutT *l)
{
  static const long rooks[8][2] = { { -7, -3 }, { -5, 5 }, { -3, -7 }, { -1, 1 },
                                    { 1, 7 },   { 3, -1 }, { 5, -5 },  { 7, 3 } };
  unsigned long i;

  h5AafLayoutClear(l);
  l->chips = chips;
  if (chips != 4 || samples != 8 || sli != 1 || samplesPerChip != 2 || !analog) {
    l->why = "FX_GLIDE_AA8_ROOKS covers 4 chips with 8 samples (cfg 8) only";
    return 0;
  }
  l->name = "8-rooks 8x (4 chips, cfg 8, jitter only)";
  l->samples = 8;
  for (i = 0; i < 8; i++) {
    l->sx[i] = rooks[i][0];
    l->sy[i] = rooks[i][1];
  }
  l->lodAuto = -2;
  h5AafFillRow(l, lowerLeft);
  return 1;
}

/* FX_GLIDE_AA_LOD_BIAS=auto (r08 section 9's table), in quarter steps: -0.5
 * for every stock mode, 2-chip Quincunx and 8x; Q4 sharper -0.75; Q4
 * smoother -1.0. A layout that is not running (refused, rolled back) gives
 * the stock value for its sample count. */
static __inline long
h5AafLodAuto(unsigned long samples, const h5AafLayoutT *running)
{
  if (samples <= 1)
    return 0;
  if (running && !running->why && running->samples)
    return running->lodAuto;
  return -2;
}

/* What grTexLodBiasValue adds, in quarter steps: nothing below 2 samples */
static __inline long
h5AafLodQuarters(int mode, long number, long autoQuarters, unsigned long samples)
{
  if (samples <= 1)
    return 0;
  if (mode == H5AAF_LOD_AUTO)
    return autoQuarters;
  if (mode == H5AAF_LOD_NUMBER)
    return number;
  return 0;
}

/* _grAAOffsetValue's aaCtrl word for one chip (gsst.c), for the log */
static __inline unsigned long
h5AafAaCtrl(const unsigned long *x, const unsigned long *y, unsigned long chip,
            int enablePrimary, int enableSecondary)
{
  return (x[(chip * 2) % 8] << 0) | (y[(chip * 2) % 8] << 7) |
         (x[(chip * 2 + 1) % 8] << 14) | (y[(chip * 2 + 1) % 8] << 21) |
         (enableSecondary ? H5AAF_AACTRL_AA_ENABLE : 0) |
         (enablePrimary ? 0 : H5AAF_AACTRL_DISABLE_FIRST);
}

/* The environment variable that overrides row entry i (calibration, r08
 * section 3.4): gpci.c fills row 5 (2 chips) entry 2c from
 * FX_GLIDE_AA2_OFFSET_<axis>c, row 11 (4 chips) from FX_GLIDE_AA4_OFFSET_<axis>c
 * and row 12 (8x) entry i from FX_GLIDE_AA8_OFFSET_<axis>i. An explicit value
 * wins over the table, unflipped - it is the string exactly as Glide reads it.
 * Writes the name into buf; returns 0 when the layout has no such variable. */
static __inline int
h5AafUserVar(unsigned long samples, unsigned long chips, char axis, unsigned long i,
             char *buf, unsigned long size)
{
  static const char pre2[] = "FX_GLIDE_AA2_OFFSET_", pre4[] = "FX_GLIDE_AA4_OFFSET_",
                    pre8[] = "FX_GLIDE_AA8_OFFSET_";
  const char *pre;
  unsigned long n, idx;
  if (samples == 8) {
    pre = pre8;
    idx = i;
  } else if (samples == 4 && chips == 4) {
    pre = pre4;
    idx = (i >> 1) % chips;
  } else if (samples == 2 && chips == 2) {
    pre = pre2;
    idx = (i >> 1) % chips;
  } else
    return 0;
  if (size < 23 || idx > 7)
    return 0;
  for (n = 0; pre[n]; n++)
    buf[n] = pre[n];
  buf[n++] = axis;
  buf[n++] = (char) ('0' + idx);
  buf[n] = '\0';
  return 1;
}

/* ---- 3. the scaler -------------------------------------------------------- */

/* Why a chip's video unit is not one a half-phase filter can run on (Quincunx
 * 1.1's master checks, applied to every chip involved), or NULL. */
static __inline const char *
h5AafChipWhyNot(unsigned long procCfg, unsigned long screenSize, unsigned long startCoords,
                unsigned long endCoord, unsigned long xRes, unsigned long yRes)
{
  const unsigned long w = H5AAF_SCREEN_W(screenSize), h = H5AAF_SCREEN_H(screenSize);
  if (!(procCfg & H5AAF_VPC_VIDEO_PROCESSOR_EN))
    return "video processor off";
  if (w == 0 || h == 0 || w != xRes || h != yRes)
    return "screen size differs from the Glide resolution (an up-scaled overlay)";
  if (!(procCfg & H5AAF_VPC_OVERLAY_EN) || !(procCfg & H5AAF_VPC_OVERLAY_TILED))
    return "overlay off or not tiled";
  if (procCfg & (H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN))
    return "overlay already scaled";
  if (procCfg & (H5AAF_VPC_HALF_MODE | H5AAF_VPC_INTERLACED_EN))
    return "half or interlaced video mode";
  if (procCfg & H5AAF_VPC_2X_MODE)
    return "2x video mode (two pixels a clock: 1600x1200 here) - the video unit has no "
           "bilinear filter there";
  if (procCfg & H5AAF_VPC_STEREO_EN)
    return "stereo overlay";
  if (procCfg & H5AAF_VPC_CHROMA_EN)
    return "chroma key on (the overlay does not cover the desktop)";
  if (H5AAF_COORD_X(startCoords) != 0 || H5AAF_COORD_Y(startCoords) != 0 ||
      H5AAF_COORD_X(endCoord) != w - 1 || H5AAF_COORD_Y(endCoord) != h - 1)
    return "overlay window is not full screen";
  return 0;
}

/* A filtered slave must scan out exactly the master's picture geometry - the
 * kernel copies it at the SLI/AA enable (vcr-kmd copy_video) and Glide
 * re-writes vidScreenSize through the snoop. A difference is a state these
 * tables were not made for: refused, never "fixed" (Quincunx 1.1 copied the
 * master's geometry; nothing here changes geometry). */
static __inline const char *
h5AafSameGeometry(unsigned long mCfg, unsigned long mSize, unsigned long mStart,
                  unsigned long mEnd, unsigned long mStride, unsigned long mDudxOfs,
                  unsigned long cCfg, unsigned long cSize, unsigned long cStart,
                  unsigned long cEnd, unsigned long cStride, unsigned long cDudxOfs)
{
  if ((cCfg & H5AAF_VPC_PIXFMT_MASK) != (mCfg & H5AAF_VPC_PIXFMT_MASK))
    return "pixel format differs from the master's";
  if ((cCfg & H5AAF_VPC_2X_MODE) != (mCfg & H5AAF_VPC_2X_MODE))
    return "2x video mode differs from the master's";
  if (cSize != mSize)
    return "vidScreenSize differs from the master's";
  if (cStart != mStart || cEnd != mEnd)
    return "overlay window differs from the master's";
  if (cStride != mStride)
    return "vidDesktopOverlayStride differs from the master's";
  if ((cDudxOfs & ~H5AAF_DELTA_OFFSET) != (mDudxOfs & ~H5AAF_DELTA_OFFSET))
    return "overlay source width (vidOverlayDudxOffsetSrcWidth 31:19) differs from the master's";
  return 0;
}

typedef struct {
  unsigned long procCfg;        /* the chip's vidProcCfg: H+V scaling and the filter mode set */
  unsigned long dudx, dvdy;     /* H5AAF_DDA_STEP */
  unsigned long dudxOffsetSrcWidth; /* the chip's own source width (31:19) + phase X (0.19) */
  unsigned long dvdyOffset;     /* phase Y (0.19) */
  unsigned long phaseX, phaseY;
} h5AafScalerT;

/* The values a filtered chip gets. phaseX/phaseY < 0 = Quincunx 1.1's
 * 0x40000 + extent/2; else that 0.19 value (FX_GLIDE_AA_FILTER_PHASE_X/_Y). */
static __inline void
h5AafScaler(unsigned long procCfg, unsigned long dudxOffsetSrcWidth, unsigned long width,
            unsigned long height, unsigned long filterMode, long phaseX, long phaseY,
            h5AafScalerT *s)
{
  s->phaseX = (phaseX < 0 ? H5AAF_HALF_PHASE + (width >> 1) : (unsigned long) phaseX) &
              H5AAF_DELTA_OFFSET;
  s->phaseY = (phaseY < 0 ? H5AAF_HALF_PHASE + (height >> 1) : (unsigned long) phaseY) &
              H5AAF_DELTA_OFFSET;
  s->dudx = s->dvdy = H5AAF_DDA_STEP;
  s->dudxOffsetSrcWidth = (dudxOffsetSrcWidth & ~H5AAF_DELTA_OFFSET) | s->phaseX;
  s->dvdyOffset = s->phaseY;
  s->procCfg = (procCfg & ~H5AAF_VPC_SCALER_BITS) | H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN |
               ((filterMode & 3UL) << H5AAF_VPC_FILTER_SHIFT);
}

/* The read-back test of a filtered chip (Quincunx 1.1's, field for field) */
static __inline int
h5AafScalerMatches(const h5AafScalerT *s, unsigned long cfg, unsigned long dudx,
                   unsigned long dvdy, unsigned long dudxOfs, unsigned long dvdyOfs)
{
  return (cfg & H5AAF_VPC_SCALER_BITS) == (s->procCfg & H5AAF_VPC_SCALER_BITS) &&
         (dudx & H5AAF_DELTA) == s->dudx && (dvdy & H5AAF_DELTA) == s->dvdy &&
         dudxOfs == s->dudxOffsetSrcWidth && (dvdyOfs & H5AAF_DELTA_OFFSET) == s->dvdyOffset;
}

/* The restore puts back ONLY what the filter changed - the scaler bits of
 * vidProcCfg and the phase bits of vidOverlayDudxOffsetSrcWidth - over what
 * the register holds now, so a stale saved word can never carry another
 * mode's pixel format, 2x bit or source width into the chip. */
static __inline unsigned long
h5AafRestoreProcCfg(unsigned long now, unsigned long saved)
{
  return (now & ~H5AAF_VPC_SCALER_BITS) | (saved & H5AAF_VPC_SCALER_BITS);
}

static __inline unsigned long
h5AafRestoreDudxOfs(unsigned long now, unsigned long saved)
{
  return (now & ~H5AAF_DELTA_OFFSET) | (saved & H5AAF_DELTA_OFFSET);
}

/* Is a chip's scaler running the resolve filter (any phase)? For the logs and
 * the close-time "still filtering" check. */
static __inline int
h5AafScalerIsFiltering(unsigned long procCfg, unsigned long dudx, unsigned long dvdy)
{
  return (procCfg & H5AAF_VPC_SCALER_BITS) ==
             (H5AAF_VPC_HSCALE_EN | H5AAF_VPC_VSCALE_EN |
              (H5AAF_FILTER_BILINEAR << H5AAF_VPC_FILTER_SHIFT)) &&
         (dudx & H5AAF_DELTA) == H5AAF_DDA_STEP && (dvdy & H5AAF_DELTA) == H5AAF_DDA_STEP;
}

/* ---- 4. the sequence: check, save, write, read back, roll back, restore ------
 * Over a register accessor - in the DLL the chips' MMIO register pages
 * (hwcaaf.c), in the native test a mock board - so the order of the writes,
 * the chips they reach and the values they carry are tested without a board.
 * Quincunx 1.1's hwcQuincunxApply / hwcQuincunxRestore, generalised to any
 * set of filtered chips, with these departures (hwcaaf.c's header says why):
 * no geometry write ever (a chip not already scanning the master's picture is
 * refused), the video-processor pulse only when asked, vidPixelBufThold only
 * when asked, a restore that writes back only the fields it changed, a
 * rollback that reads EVERY chip again (one that still differs is a "BOARD
 * STATE CHANGED" banner, never "rolled back"), and a swap-time resume
 * computed and checked from the chips as they are then, not from the open's
 * words. */
#define H5AAF_R_PROCCFG   0     /* vidProcCfg */
#define H5AAF_R_SIZE      1     /* vidScreenSize */
#define H5AAF_R_START     2     /* vidOverlayStartCoords */
#define H5AAF_R_END       3     /* vidOverlayEndScreenCoord */
#define H5AAF_R_STRIDE    4     /* vidDesktopOverlayStride */
#define H5AAF_R_DUDXOFS   5     /* vidOverlayDudxOffsetSrcWidth */
#define H5AAF_R_DUDX      6     /* vidOverlayDudx */
#define H5AAF_R_DVDY      7     /* vidOverlayDvdy */
#define H5AAF_R_DVDYOFS   8     /* vidOverlayDvdyOffset */
#define H5AAF_R_THOLD     9     /* vidPixelBufThold */
#define H5AAF_R_COUNT     10

#if defined(_WIN32)
#  define H5AAF_SNPRINTF _snprintf    /* msvcrt's: the DLL imports it already */
#else
#  define H5AAF_SNPRINTF snprintf
#endif

typedef struct {
  void *ctx;
  unsigned long (*rd)(void *ctx, unsigned long chip, int reg);
  void          (*wr)(void *ctx, unsigned long chip, int reg, unsigned long val);
  void          (*log)(void *ctx, const char *line);   /* may be 0 */
  void          (*trace)(void *ctx, const char *step, unsigned long chip, unsigned long val);
} h5AafIo;

typedef struct { unsigned long r[H5AAF_R_COUNT]; } h5AafChipRegs;

typedef struct {
  int           active;         /* the filtered chips carry the scaler words, read back */
  int           suspended;      /* GR_AA_MULTI_SAMPLE disabled: taken off at a swap */
  int           restoreFailed;  /* a suspend's restore did not read back: the close tries again */
  int           resumeOff;      /* a resume was refused: the filter stays off for the open */
  int           boardChanged;   /* after a rollback a chip still did not read what it held */
  h5AafLayoutT  lay;
  unsigned long filterMode;     /* H5AAF_FILTER_* (FX_GLIDE_AA_FILTER_MODE) */
  unsigned long pulse;          /* FX_GLIDE_AA_FILTER_PULSE */
  long          tholdWant;      /* H5AAF_THOLD_* or a threshold (FX_GLIDE_AA_FILTER_THOLD) */
  long          phaseX, phaseY; /* -1 = Quincunx 1.1's, else 0.19 (FX_GLIDE_AA_FILTER_PHASE_X/_Y) */
  unsigned long xRes, yRes;
  h5AafChipRegs saved[4];       /* every chip of the layout, read before the first write */
  unsigned long tholdWord[4];
  h5AafScalerT  sc[4];          /* the words each filtered chip gets */
  unsigned long toggles;        /* suspend + resume */
  unsigned long writes;         /* register writes made (all of them) */
} h5AafState;

#define H5AAF_TOGGLES_LOGGED 16UL   /* suspend/resume lines per open; the rest are counted */

static __inline void
h5AafLogf(const h5AafIo *io, char *buf, unsigned long size)
{
  buf[size - 1] = '\0';
  if (io->log)
    io->log(io->ctx, buf);
}

static __inline void
h5AafW(const h5AafIo *io, h5AafState *st, unsigned long chip, int reg, unsigned long v)
{
  st->writes++;
  io->wr(io->ctx, chip, reg, v);
}

static __inline void
h5AafReadChip(const h5AafIo *io, unsigned long chip, h5AafChipRegs *r)
{
  int i;
  for (i = 0; i < H5AAF_R_COUNT; i++)
    r->r[i] = io->rd(io->ctx, chip, i);
}

static __inline const char *
h5AafRole(unsigned long chips, unsigned long c)
{
  if (chips == 4)
    return c == 0 ? "master (DAC, analog pair)" : c == 1 ? "feeder -> chip 0"
         : c == 2 ? "analog pair (DAC)" : "feeder -> chip 2";
  return c == 0 ? "master" : "slave -> chip 0";
}

/* the register names, for the lines that say which register of a chip moved */
static __inline const char *
h5AafRegName(int reg)
{
  static const char *const n[H5AAF_R_COUNT] = {
    "vidProcCfg", "vidScreenSize", "vidOverlayStartCoords", "vidOverlayEndScreenCoord",
    "vidDesktopOverlayStride", "vidOverlayDudxOffsetSrcWidth", "vidOverlayDudx",
    "vidOverlayDvdy", "vidOverlayDvdyOffset", "vidPixelBufThold" };
  return reg >= 0 && reg < H5AAF_R_COUNT ? n[reg] : "?";
}

/* the registers of r that differ from was, as "name was->now ..." into buf;
 * returns how many differ */
static __inline int
h5AafDiff(char *buf, unsigned long size, const h5AafChipRegs *was, const h5AafChipRegs *r)
{
  unsigned long used = 0;
  int i, n = 0;
  buf[0] = '\0';
  for (i = 0; i < H5AAF_R_COUNT; i++)
    if (r->r[i] != was->r[i]) {
      n++;
      if (used + 1 < size) {
        H5AAF_SNPRINTF(buf + used, size - used, "%s%s %08lx->%08lx", used ? " " : "",
                       h5AafRegName(i), was->r[i], r->r[i]);
        buf[size - 1] = '\0';
        while (used < size && buf[used])
          used++;
      }
    }
  return n;
}

static __inline const char *
h5AafFmt(char *buf, unsigned long size, const h5AafChipRegs *r)
{
  H5AAF_SNPRINTF(buf, size, "cfg=%08lx dudx=%08lx dvdy=%08lx dudxOfs=%08lx dvdyOfs=%08lx "
                 "thold=%08lx size=%08lx end=%08lx stride=%08lx",
                 r->r[H5AAF_R_PROCCFG], r->r[H5AAF_R_DUDX], r->r[H5AAF_R_DVDY],
                 r->r[H5AAF_R_DUDXOFS], r->r[H5AAF_R_DVDYOFS], r->r[H5AAF_R_THOLD],
                 r->r[H5AAF_R_SIZE], r->r[H5AAF_R_END], r->r[H5AAF_R_STRIDE]);
  buf[size - 1] = '\0';
  return buf;
}

/* the open line's "Diag\AaFilter=<this>": "(absent)0" (what every log before
 * this read wrote), a DWORD's value, or an UNREADABLE one with what the read
 * found and what it does (h5AafDiagState) */
static __inline char *
h5AafDiagShown(char *buf, unsigned long size, int state, unsigned long value, unsigned long type,
               unsigned long bytes, long openErr, long queryErr)
{
  if (state == H5AAF_DIAG_ABSENT)
    H5AAF_SNPRINTF(buf, size, "(absent)0");
  else if (state == H5AAF_DIAG_DWORD)
    H5AAF_SNPRINTF(buf, size, "%lu", value);
  else
    H5AAF_SNPRINTF(buf, size, "UNREADABLE (type %lu, %lu bytes, open %ld, query %ld): read as 0, "
                   "the kill switch", type, bytes, openErr, queryErr);
  buf[size - 1] = '\0';
  return buf;
}

/* The chips of a layout, as read in regs, against what the tables were made
 * for: the master always, a slave when it is filtered. Returns NULL, or why
 * nothing may be written (written into whyBuf). */
static __inline const char *
h5AafCheckRegs(const h5AafState *st, const h5AafChipRegs *regs, char *whyBuf,
               unsigned long whySize)
{
  unsigned long c;
  const char *why;

  for (c = 0; c < st->lay.chips; c++) {
    const h5AafChipRegs *m = &regs[0], *r = &regs[c];
    if (c && !(st->lay.filterMask & (1UL << c)))
      continue;                 /* the master is always checked; slaves when filtered */
    why = h5AafChipWhyNot(r->r[H5AAF_R_PROCCFG], r->r[H5AAF_R_SIZE], r->r[H5AAF_R_START],
                          r->r[H5AAF_R_END], st->xRes, st->yRes);
    if (!why && c)
      why = h5AafSameGeometry(m->r[H5AAF_R_PROCCFG], m->r[H5AAF_R_SIZE], m->r[H5AAF_R_START],
                              m->r[H5AAF_R_END], m->r[H5AAF_R_STRIDE], m->r[H5AAF_R_DUDXOFS],
                              r->r[H5AAF_R_PROCCFG], r->r[H5AAF_R_SIZE], r->r[H5AAF_R_START],
                              r->r[H5AAF_R_END], r->r[H5AAF_R_STRIDE], r->r[H5AAF_R_DUDXOFS]);
    if (why) {
      H5AAF_SNPRINTF(whyBuf, whySize, "chip%lu (%s): %s", c, h5AafRole(st->lay.chips, c), why);
      whyBuf[whySize - 1] = '\0';
      return whyBuf;
    }
  }
  return 0;
}

/* the words each filtered chip gets, from its own registers as saved */
static __inline void
h5AafScalerWords(h5AafState *st)
{
  unsigned long c;
  for (c = 0; c < st->lay.chips; c++)
    if (st->lay.filterMask & (1UL << c)) {
      h5AafScaler(st->saved[c].r[H5AAF_R_PROCCFG], st->saved[c].r[H5AAF_R_DUDXOFS], st->xRes,
                  st->yRes, st->filterMode, st->phaseX, st->phaseY, &st->sc[c]);
      st->tholdWord[c] = st->tholdWant == H5AAF_THOLD_MASTER ? st->saved[0].r[H5AAF_R_THOLD]
                       : st->tholdWant >= 0 ? h5AafTholdWord((unsigned long) st->tholdWant)
                       : st->saved[c].r[H5AAF_R_THOLD];
    }
}

/* The chips against what the tables were made for, then the save of every
 * chip of the layout - before the first write. mapped: bit c = chip c's
 * register page is reachable. Returns NULL, or why nothing may be written
 * (written into whyBuf). */
static __inline const char *
h5AafCheckAndSave(const h5AafIo *io, h5AafState *st, unsigned long mapped, char *whyBuf,
                  unsigned long whySize)
{
  unsigned long c;
  const char *why;

  for (c = 0; c < st->lay.chips; c++) {
    if (!(mapped & (1UL << c))) {
      H5AAF_SNPRINTF(whyBuf, whySize, "chip%lu has no register mapping (GET_SLAVE_REGS)", c);
      whyBuf[whySize - 1] = '\0';
      return whyBuf;
    }
    h5AafReadChip(io, c, &st->saved[c]);
  }
  why = h5AafCheckRegs(st, st->saved, whyBuf, whySize);
  if (why)
    return why;
  h5AafScalerWords(st);
  return 0;
}

/* A resume (grEnable(GR_AA_MULTI_SAMPLE) again, at a swap) starts from the
 * chips as they are NOW, never from the words computed at the open: every
 * chip of the layout is read again and checked as the open checks it (the
 * master and each filtered slave - a video processor turned off, a format or
 * a geometry changed meanwhile is refused, not overwritten), the read becomes
 * the state the next restore puts back and the "unchanged" reference for the
 * other chips, and the filtered chips' words are computed again from it.
 * Returns NULL, or why the filter must stay off (st is then unchanged). */
static __inline const char *
h5AafRecheck(const h5AafIo *io, h5AafState *st, char *whyBuf, unsigned long whySize)
{
  h5AafChipRegs now[4];
  unsigned long c;
  const char *why;

  for (c = 0; c < st->lay.chips && c < 4; c++)
    h5AafReadChip(io, c, &now[c]);
  why = h5AafCheckRegs(st, now, whyBuf, whySize);
  if (why)
    return why;
  for (c = 0; c < st->lay.chips && c < 4; c++)
    st->saved[c] = now[c];
  h5AafScalerWords(st);
  return 0;
}

/* one filtered chip: the DDA steps, the threshold (if asked), the phases, and
 * vidProcCfg last - pulsed off and on (Quincunx 1.1) only when asked */
static __inline void
h5AafWriteChip(const h5AafIo *io, h5AafState *st, unsigned long c, unsigned long pulse)
{
  const h5AafScalerT *sc = &st->sc[c];
  if (io->trace)
    io->trace(io->ctx, "aafilter: scaler writes (reg=chip val=new vidProcCfg)", c, sc->procCfg);
  h5AafW(io, st, c, H5AAF_R_DUDX, sc->dudx);
  h5AafW(io, st, c, H5AAF_R_DVDY, sc->dvdy);
  if (st->tholdWant != H5AAF_THOLD_LEAVE)
    h5AafW(io, st, c, H5AAF_R_THOLD, st->tholdWord[c]);
  h5AafW(io, st, c, H5AAF_R_DUDXOFS, sc->dudxOffsetSrcWidth);
  h5AafW(io, st, c, H5AAF_R_DVDYOFS, sc->dvdyOffset);
  if (pulse) {
    h5AafW(io, st, c, H5AAF_R_PROCCFG, sc->procCfg & ~H5AAF_VPC_VIDEO_PROCESSOR_EN);
    h5AafW(io, st, c, H5AAF_R_PROCCFG,
           sc->procCfg | (st->saved[c].r[H5AAF_R_PROCCFG] & H5AAF_VPC_VIDEO_PROCESSOR_EN));
  } else
    h5AafW(io, st, c, H5AAF_R_PROCCFG, sc->procCfg);
  if (io->trace)
    io->trace(io->ctx, "aafilter: scaler written (reg=chip)", c, 0);
}

/* one filtered chip back: the scaler stops first (Quincunx 1.1), then only the
 * fields the filter changed, over what each register holds now */
static __inline void
h5AafRestoreChip(const h5AafIo *io, h5AafState *st, unsigned long c)
{
  const h5AafChipRegs *sv = &st->saved[c];
  const unsigned long now = io->rd(io->ctx, c, H5AAF_R_PROCCFG);
  if (io->trace)
    io->trace(io->ctx, "aafilter: scaler restore (reg=chip val=vidProcCfg)", c,
              h5AafRestoreProcCfg(now, sv->r[H5AAF_R_PROCCFG]));
  h5AafW(io, st, c, H5AAF_R_PROCCFG, now & ~H5AAF_VPC_SCALER_BITS);
  h5AafW(io, st, c, H5AAF_R_DUDX, sv->r[H5AAF_R_DUDX]);
  h5AafW(io, st, c, H5AAF_R_DVDY, sv->r[H5AAF_R_DVDY]);
  h5AafW(io, st, c, H5AAF_R_DVDYOFS, sv->r[H5AAF_R_DVDYOFS]);
  h5AafW(io, st, c, H5AAF_R_DUDXOFS,
         h5AafRestoreDudxOfs(io->rd(io->ctx, c, H5AAF_R_DUDXOFS), sv->r[H5AAF_R_DUDXOFS]));
  if (st->tholdWant != H5AAF_THOLD_LEAVE)
    h5AafW(io, st, c, H5AAF_R_THOLD, sv->r[H5AAF_R_THOLD]);
  h5AafW(io, st, c, H5AAF_R_PROCCFG, h5AafRestoreProcCfg(now, sv->r[H5AAF_R_PROCCFG]));
  if (io->trace)
    io->trace(io->ctx, "aafilter: scaler restored (reg=chip)", c, 0);
}

static __inline int
h5AafRestoredOk(const h5AafState *st, unsigned long c, const h5AafChipRegs *r)
{
  const h5AafChipRegs *sv = &st->saved[c];
  return (r->r[H5AAF_R_PROCCFG] & H5AAF_VPC_SCALER_BITS) ==
             (sv->r[H5AAF_R_PROCCFG] & H5AAF_VPC_SCALER_BITS) &&
         r->r[H5AAF_R_DUDX] == sv->r[H5AAF_R_DUDX] && r->r[H5AAF_R_DVDY] == sv->r[H5AAF_R_DVDY] &&
         (r->r[H5AAF_R_DVDYOFS] & H5AAF_DELTA_OFFSET) == (sv->r[H5AAF_R_DVDYOFS] & H5AAF_DELTA_OFFSET) &&
         (r->r[H5AAF_R_DUDXOFS] & H5AAF_DELTA_OFFSET) == (sv->r[H5AAF_R_DUDXOFS] & H5AAF_DELTA_OFFSET) &&
         (st->tholdWant == H5AAF_THOLD_LEAVE || r->r[H5AAF_R_THOLD] == sv->r[H5AAF_R_THOLD]);
}

/* every filtered chip back, master first (its writes are snooped by the
 * slaves, whose own restore then comes after), each read back. Returns 1 when
 * every chip took it. verbose 0 logs a chip only when it did not. */
static __inline int
h5AafRestoreAll(const h5AafIo *io, h5AafState *st, const char *when, int verbose)
{
  unsigned long c;
  int ok = 1, good;
  char line[400], buf[200];
  h5AafChipRegs r;

  for (c = 0; c < st->lay.chips; c++)
    if (st->lay.filterMask & (1UL << c))
      h5AafRestoreChip(io, st, c);
  for (c = 0; c < st->lay.chips; c++)
    if (st->lay.filterMask & (1UL << c)) {
      h5AafReadChip(io, c, &r);
      good = h5AafRestoredOk(st, c, &r);
      ok &= good;
      if (verbose || !good) {
        H5AAF_SNPRINTF(line, sizeof line, "%s: chip%lu %s restored, read back %s -> %s", when, c,
                       h5AafRole(st->lay.chips, c), h5AafFmt(buf, sizeof buf, &r),
                       good ? "ok (stock scaler)" : "MISMATCH - the chip did not take the restore");
        h5AafLogf(io, line, sizeof line);
      }
    }
  return ok;
}

/* After a rollback: every UNfiltered chip read again against what it held
 * before the first write. A write that reached another chip (the case the
 * read-back exists for) may have changed one - and the rollback's own writes
 * may have reached it again - so "rolled back" is only said when every chip of
 * the layout reads what it held. Returns 1 when they all do; otherwise the
 * board is NOT in the state the open found it in, said in a banner, and
 * st->boardChanged is set. Nothing is written here: the register map is
 * evidently not what this code assumes, and another write is a guess. */
static __inline int
h5AafRollbackCheck(const h5AafIo *io, h5AafState *st, const char *when, int filteredOk)
{
  unsigned long c;
  int intact = 1;
  char line[700], diff[480];
  h5AafChipRegs r;

  for (c = 0; c < st->lay.chips; c++)
    if (!(st->lay.filterMask & (1UL << c))) {
      h5AafReadChip(io, c, &r);
      if (h5AafDiff(diff, sizeof diff, &st->saved[c], &r)) {
        intact = 0;
        H5AAF_SNPRINTF(line, sizeof line, "%s: chip%lu %s (not filtered) after the rollback STILL "
                       "CHANGED: %s", when, c, h5AafRole(st->lay.chips, c), diff);
        h5AafLogf(io, line, sizeof line);
      }
    }
  if (intact && filteredOk) {
    H5AAF_SNPRINTF(line, sizeof line, "%s: rolled back - every filtered chip reads its stock "
                   "scaler again and every other chip what it held; the stock jitter and merge stay",
                   when);
  } else {
    st->boardChanged = 1;
    H5AAF_SNPRINTF(line, sizeof line, "%s: !!! BOARD STATE CHANGED - %s did not read back what it "
                   "held before the first write. The register map is not what this code assumes: "
                   "nothing more is written. Set Diag\\AaFilter=0 (REG_DWORD) and reboot "
                   "(safe-reboot.py) before another AA round", when,
                   !intact && !filteredOk ? "a filtered chip and an unfiltered chip"
                   : !intact ? "an unfiltered chip" : "a filtered chip");
  }
  h5AafLogf(io, line, sizeof line);
  return intact && filteredOk;
}

/* write every filtered chip (master first), then read every chip of the
 * layout: a filtered chip must read what was written, an unfiltered one what
 * it held before - a write that reached another chip is a failure, not a
 * curiosity. On any mismatch every filtered chip is restored and every chip
 * read again (h5AafRollbackCheck). Returns 1 when the filter runs. verbose 0
 * logs only a mismatch. */
static __inline int
h5AafWriteAll(const h5AafIo *io, h5AafState *st, unsigned long pulse, const char *when,
              int verbose)
{
  unsigned long c;
  int ok = 1, good;
  char line[600], buf[200];
  h5AafChipRegs r;

  for (c = 0; c < st->lay.chips; c++)
    if (st->lay.filterMask & (1UL << c))
      h5AafWriteChip(io, st, c, pulse);
  for (c = 0; c < st->lay.chips; c++) {
    h5AafReadChip(io, c, &r);
    if (st->lay.filterMask & (1UL << c)) {
      good = h5AafScalerMatches(&st->sc[c], r.r[H5AAF_R_PROCCFG], r.r[H5AAF_R_DUDX],
                                r.r[H5AAF_R_DVDY], r.r[H5AAF_R_DUDXOFS], r.r[H5AAF_R_DVDYOFS]) &&
             (st->tholdWant == H5AAF_THOLD_LEAVE || r.r[H5AAF_R_THOLD] == st->tholdWord[c]);
      if (verbose || !good) {
        H5AAF_SNPRINTF(line, sizeof line, "%s: chip%lu %s %s wrote cfg=%08lx dudx=%08lx "
                       "dvdy=%08lx dudxOfs=%08lx dvdyOfs=%08lx%s | read back %s -> %s", when, c,
                       h5AafRole(st->lay.chips, c),
                       st->filterMode == H5AAF_FILTER_BILINEAR ? "BILINEAR"
                                                               : "POINT-FILTER (diagnostic)",
                       st->sc[c].procCfg, st->sc[c].dudx, st->sc[c].dvdy,
                       st->sc[c].dudxOffsetSrcWidth, st->sc[c].dvdyOffset,
                       pulse ? " (video processor pulsed)" : "", h5AafFmt(buf, sizeof buf, &r),
                       good ? "ok" : "MISMATCH");
        h5AafLogf(io, line, sizeof line);
      }
    } else {
      const h5AafChipRegs *sv = &st->saved[c];
      int i;
      good = 1;
      for (i = 0; i < H5AAF_R_COUNT; i++)
        good &= r.r[i] == sv->r[i];
      if (verbose || !good) {
        H5AAF_SNPRINTF(line, sizeof line, "%s: chip%lu %s point (not written) read back %s -> %s",
                       when, c, h5AafRole(st->lay.chips, c), h5AafFmt(buf, sizeof buf, &r),
                       good ? "unchanged" : "CHANGED - a write reached a chip it was not for");
        h5AafLogf(io, line, sizeof line);
      }
    }
    ok &= good;
  }
  if (!ok) {
    H5AAF_SNPRINTF(line, sizeof line, "%s: read-back MISMATCH - rolling every filtered chip back",
                   when);
    h5AafLogf(io, line, sizeof line);
    h5AafRollbackCheck(io, st, "rollback", h5AafRestoreAll(io, st, "rollback", 1));
  }
  return ok;
}

/* grBufferSwap, once a frame: GR_AA_MULTI_SAMPLE disabled takes the filter
 * off (the close's restore), enabled again puts it back (no pulse: the
 * board is scanning out a game). A resume starts from the chips as they are
 * now (h5AafRecheck), never from the words of the open: refused - a chip
 * changed meanwhile, or the suspend's own restore did not read back - the
 * filter stays off for the rest of the open, and so it does when the resume
 * does not read back. Past H5AAF_TOGGLES_LOGGED toggles neither log lines nor
 * trace steps are written (each trace step is a FlushFileBuffers): a failure
 * is still logged. */
static __inline void
h5AafSwap(const h5AafIo *io, h5AafState *st, int wantOn)
{
  char line[400], why[200];
  int verbose;
  h5AafIo q;
  if (!st->active)
    return;
  if (wantOn && st->suspended) {
    if (st->resumeOff)
      return;                   /* refused once: off for the rest of the open */
    st->toggles++;
    verbose = st->toggles <= H5AAF_TOGGLES_LOGGED;
    q = *io;
    if (!verbose)
      q.trace = 0;
    if (verbose) {
      H5AAF_SNPRINTF(line, sizeof line, "swap: GR_AA_MULTI_SAMPLE enabled again - the filter goes "
                     "back on (toggle %lu)", st->toggles);
      h5AafLogf(io, line, sizeof line);
    }
    if (st->restoreFailed) {
      st->resumeOff = 1;
      H5AAF_SNPRINTF(line, sizeof line, "resume: REFUSED - the suspend's restore did not read back; "
                     "the filter stays off for the rest of this open (the close tries the restore "
                     "again)");
      h5AafLogf(io, line, sizeof line);
      return;
    }
    if (h5AafRecheck(&q, st, why, sizeof why)) {
      st->resumeOff = 1;
      H5AAF_SNPRINTF(line, sizeof line, "resume: REFUSED - %s; nothing written, the filter stays "
                     "off for the rest of this open", why);
      h5AafLogf(io, line, sizeof line);
      return;
    }
    st->suspended = 0;
    if (!h5AafWriteAll(&q, st, 0, "resume", verbose)) {
      st->active = 0;
      H5AAF_SNPRINTF(line, sizeof line, "resume: FAILED - the filter stays off for the rest of "
                     "this open");
      h5AafLogf(io, line, sizeof line);
    }
  } else if (!wantOn && !st->suspended) {
    st->toggles++;
    verbose = st->toggles <= H5AAF_TOGGLES_LOGGED;
    q = *io;
    if (!verbose)
      q.trace = 0;
    if (verbose) {
      H5AAF_SNPRINTF(line, sizeof line, "swap: GR_AA_MULTI_SAMPLE disabled - the filter comes off "
                     "(toggle %lu)", st->toggles);
      h5AafLogf(io, line, sizeof line);
    }
    if (!h5AafRestoreAll(&q, st, "suspend", verbose))
      st->restoreFailed = 1;    /* logged by the restore; the close tries again */
    st->suspended = 1;
  }
}

/* the close: read every filtered chip BEFORE the restore (the proof the filter
 * ran the whole session), then restore. Nothing when it never became active,
 * or when a suspend already put it back - unless that suspend's restore did
 * not read back, which the close tries again. */
static __inline void
h5AafClose(const h5AafIo *io, h5AafState *st, const char *why)
{
  unsigned long c;
  char line[400], buf[200];
  h5AafChipRegs r;

  if (!st->active)
    return;
  if (st->suspended && !st->restoreFailed) {
    H5AAF_SNPRINTF(line, sizeof line, "%s: the filter was off (GR_AA_MULTI_SAMPLE disabled) - "
                   "nothing to restore", why);
    h5AafLogf(io, line, sizeof line);
  } else {
    for (c = 0; c < st->lay.chips; c++)
      if (st->lay.filterMask & (1UL << c)) {
        h5AafReadChip(io, c, &r);
        H5AAF_SNPRINTF(line, sizeof line, "%s: chip%lu %s before the restore %s -> %s", why, c,
                       h5AafRole(st->lay.chips, c), h5AafFmt(buf, sizeof buf, &r),
                       h5AafScalerMatches(&st->sc[c], r.r[H5AAF_R_PROCCFG], r.r[H5AAF_R_DUDX],
                                          r.r[H5AAF_R_DVDY], r.r[H5AAF_R_DUDXOFS],
                                          r.r[H5AAF_R_DVDYOFS])
                           ? "still the resolve filter" : "NOT what the open wrote");
        h5AafLogf(io, line, sizeof line);
      }
    h5AafRestoreAll(io, st, why, 1);
  }
  H5AAF_SNPRINTF(line, sizeof line, "%s: %s done, %lu suspend/resume toggle(s)%s", why,
                 st->lay.name, st->toggles,
                 st->resumeOff ? " (a resume was refused: off since then)" : "");
  h5AafLogf(io, line, sizeof line);
  st->active = 0;
  st->suspended = 0;
  st->restoreFailed = 0;
  st->resumeOff = 0;
}

#endif /* H5AAFILTER_H_INCLUDED */
