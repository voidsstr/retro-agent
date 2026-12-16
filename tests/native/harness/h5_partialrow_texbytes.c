/* h5_partialrow_texbytes.c - driver program for tests/python/test_h5_partialrow_texbytes.py
 *
 * OUR h5 (Voodoo 4/5) Glide, fork voidsstr/retro3dfx-glide (clean-room lane, NOT the vintage
 * retro-3dfx Glide): what grTexDownloadMipMapLevelPartialRowExt (glide3/src/gtexdl.c) adds to
 * gc->stats.texBytes, against the dwords it really hands the download routine.
 *
 * The defect (094g final review, 2026-12-16; upstream code, koolsmoky 2007): in the
 * uncompressed branch `min_s` is converted to BYTES (`min_s = (min_s*bitsPerTexel)/8`) and
 * `max_s` is then set in DWORDS, and the counter added `(max_s-min_s) * (max_t - t + 1) * 4` -
 * for any row starting past about a quarter of the level that is NEGATIVE, added to an FxU32.
 * Our ICD sends every sub-rectangle narrower than its level this way (fxtexman.c
 * fxTMReloadSubRect, ICD 0.1.74+), one row a call: Quake II's dynamic lightmaps. FX_GLIDE_OSD
 * full shows texBytes per frame, and gosd_delta32 reads a counter that went backwards as an
 * application's grResetTriStats - so the panel printed the session's whole byte count (or a
 * wrapped ~4 GB) divided by one window's frames. The fix counts the dwords handed to the
 * download routine: `max_s * (max_t - t + 1) * 4`, as grTexDownloadMipmapLevelPartial does.
 *
 * The python test writes the function's "Do the download" block, extracted VERBATIM from the
 * true gtexdl.c, into texbytes_new.inc, and the same block of the commit before the fix into
 * texbytes_old.inc; PR_HEADER names h5partialrow.h (the block calls h5PartialRowWidthSel) and
 * OSD_HEADER gosd.h. The function's prologue - `int max_t = t;` and `max_s++;` - is replicated
 * below (the python test pins those lines in the source). Each block runs against the same
 * recording dispatch table; checked:
 *   (a) the fixed block adds exactly 4 x the dwords it hands the routine, for every row of
 *       every 8/16/32-bit level width 1..256 at every start and end, three rows t, and every
 *       FXT1/DXT1/DXT3 level - and nothing when it sends nothing (`goto all_done`);
 *   (b) the old block hands the routine EXACTLY what the fixed one does (the same routine,
 *       address, dwords, rows and data pointer) - only the counter differs;
 *   (c) the old block's counter is wrong: the review's witness (a 16-texel 16 bpp row at
 *       s0=48 adds -352; 32 bpp -704), and how many rows it miscounts / counts negative;
 *   (d) through the overlay's own statistics window (gosd.h gosd_stats_frame, 60 fps, the
 *       QueryPerformanceCounter rate .124 reports, 8 MB loaded first, then 8 lightmap patches
 *       of 16 rows at s0=48 a frame): the fixed counter shows TEX 4 KB a frame in every
 *       window, the old one garbage.
 * Prints one line per check; the last line is "PASSED: 0 failure(s)" or "FAILED: n failure(s)"
 * and the exit status is 1 on any failure (the old block's own lines are reports, not
 * failures: they are what the python test reads to prove the check bites).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned int FxU32;
typedef int FxI32;

#include PR_HEADER     /* h5partialrow.h: h5PartialRowWidthSel */
#include OSD_HEADER    /* gosd.h: gosd_stats_t, gosd_stats_frame */

/* ---- the Glide names the block uses, with this harness's own values ------------------ */
#define GR_TEXFMT_ARGB_CMP_FXT1 0x11     /* g3ext.h */
#define GR_TEXFMT_ARGB_CMP_DXT1 0x16
#define GR_TEXFMT_ARGB_CMP_DXT2 0x17
#define GR_TEXFMT_ARGB_CMP_DXT3 0x18
#define GR_TEXFMT_ARGB_CMP_DXT4 0x19
#define GR_TEXFMT_ARGB_CMP_DXT5 0x1A
#define FMT_8   0x05                      /* GR_TEXFMT_P_8 */
#define FMT_16  0x0a                      /* GR_TEXFMT_RGB_565 */
#define FMT_32  0x12                      /* GR_TEXFMT_ARGB_8888 */
static FxU32 _grBitsPerTexel[0x20];
/* one aspect (index 0); [lod][0] = the level's width = 1 << lod, with the compressed
 * formats' block minimums (FXT1 8x4, DXTn 4x4) */
#define G3_ASPECT_TRANSLATE(__aspect) (__aspect)
#define NLOD 9
static int _grMipMapHostWH[1][NLOD][2], _grMipMapHostWHCmp4Bit[1][NLOD][2], _grMipMapHostWHDXT[1][NLOD][2];

typedef struct GrGC_s GrGC;
typedef void (*GrTexDownloadProc)(struct GrGC_s *gc, const FxU32 tmuBaseAddr, const FxI32 maxS,
                                  const FxI32 minT, const FxI32 maxT, void *texData);
typedef GrTexDownloadProc GrTexDownloadProcVector[4][5];
struct GrGC_s {
  struct { FxU32 texBytes; } stats;
  struct { GrTexDownloadProcVector *texDownloadProcs; } archDispatchProcs;
};

/* ---- the recording dispatch table ---------------------------------------------------- */
typedef struct { int calls, f, w; FxU32 addr; FxI32 maxS, minT, maxT; const void *data; } call_t;
static call_t last;
static void rec(int f, int w, FxU32 a, FxI32 ms, FxI32 t0, FxI32 t1, void *d)
{
  last.calls++; last.f = f; last.w = w; last.addr = a; last.maxS = ms; last.minT = t0; last.maxT = t1;
  last.data = d;
}
#define P(f, w) static void p_##f##_##w(GrGC *gc, const FxU32 a, const FxI32 ms, const FxI32 t0, \
                                        const FxI32 t1, void *d) { (void) gc; rec(f, w, a, ms, t0, t1, d); }
P(0,0) P(0,1) P(0,2) P(0,3) P(0,4) P(1,0) P(1,1) P(1,2) P(1,3) P(1,4)
P(2,0) P(2,1) P(2,2) P(2,3) P(2,4) P(3,0) P(3,1) P(3,2) P(3,3) P(3,4)
static GrTexDownloadProcVector procs = {
  { p_0_0, p_0_1, p_0_2, p_0_3, p_0_4 }, { p_1_0, p_1_1, p_1_2, p_1_3, p_1_4 },
  { p_2_0, p_2_1, p_2_2, p_2_3, p_2_4 }, { p_3_0, p_3_1, p_3_2, p_3_3, p_3_4 } };

/* ---- the block, twice: the fixed source and the commit before the fix ----------------- */
/* grTexDownloadMipMapLevelPartialRowExt(tmu, startAddress, thisLod, largeLod, aspectRatio,
 * format, evenOdd, data, t, min_s, max_s): the prologue lines are replicated (pinned by the
 * python test); baseAddress stands for the level's computed start (the block only adds to it) */
static int run_new(GrGC *gc, int format, int aspectRatio, int thisLod, int t, int min_s, int max_s,
                   FxU32 baseAddress, void *data)
{
  int max_t = t;
  max_s++;
#include "texbytes_new.inc"
  return 1;
all_done:
  return 0;
}

static int run_old(GrGC *gc, int format, int aspectRatio, int thisLod, int t, int min_s, int max_s,
                   FxU32 baseAddress, void *data)
{
  int max_t = t;
  max_s++;
#include "texbytes_old.inc"
  return 1;
all_done:
  return 0;
}

typedef int (*runner_t)(GrGC *, int, int, int, int, int, int, FxU32, void *);

/* one call: the counter's delta, and the routine call it made (calls == 0: none) */
static FxU32 one(runner_t run, int format, int lod, int t, int min_s, int max_s, call_t *out)
{
  static unsigned char texels[1 << 16];
  GrGC gc;
  memset(&gc, 0, sizeof gc);
  gc.stats.texBytes = 0x01000000u;
  gc.archDispatchProcs.texDownloadProcs = &procs;
  memset(&last, 0, sizeof last);
  (void) run(&gc, format, 0, lod, t, min_s, max_s, 0x00100000u, texels);
  *out = last;
  return gc.stats.texBytes - 0x01000000u;
}

static int failures;
#define CHECK(cond, ...) do { if (!(cond)) { failures++; printf("FAIL: " __VA_ARGS__); printf("\n"); } } while (0)

int main(void)
{
  static const int fmts[] = { FMT_8, FMT_16, FMT_32, GR_TEXFMT_ARGB_CMP_FXT1, GR_TEXFMT_ARGB_CMP_DXT1,
                              GR_TEXFMT_ARGB_CMP_DXT3 };
  static const int rowsT[] = { 0, 1, 5 };
  long rows = 0, sentRows = 0, oldWrong = 0, oldNegative = 0, differ = 0, newWrong = 0;
  int fi, lod, ti, s0, s1;
  call_t cn, co;
  FxU32 dn, dold;

  _grBitsPerTexel[FMT_8] = 8; _grBitsPerTexel[FMT_16] = 16; _grBitsPerTexel[FMT_32] = 32;
  _grBitsPerTexel[GR_TEXFMT_ARGB_CMP_FXT1] = 4; _grBitsPerTexel[GR_TEXFMT_ARGB_CMP_DXT1] = 4;
  _grBitsPerTexel[GR_TEXFMT_ARGB_CMP_DXT3] = 8;
  for (lod = 0; lod < NLOD; lod++) {
    _grMipMapHostWH[0][lod][0] = _grMipMapHostWH[0][lod][1] = 1 << lod;
    _grMipMapHostWHCmp4Bit[0][lod][0] = (1 << lod) < 8 ? 8 : 1 << lod;
    _grMipMapHostWHCmp4Bit[0][lod][1] = (1 << lod) < 4 ? 4 : 1 << lod;
    _grMipMapHostWHDXT[0][lod][0] = _grMipMapHostWHDXT[0][lod][1] = (1 << lod) < 4 ? 4 : 1 << lod;
  }

  /* (a)+(b): every row of every level */
  for (fi = 0; fi < (int) (sizeof fmts / sizeof fmts[0]); fi++)
    for (lod = 0; lod < NLOD; lod++) {
      const int w = 1 << lod;
      for (ti = 0; ti < 3; ti++)
        for (s0 = 0; s0 < w; s0++)
          for (s1 = s0; s1 < w; s1++) {
            dn = one(run_new, fmts[fi], lod, rowsT[ti], s0, s1, &cn);
            dold = one(run_old, fmts[fi], lod, rowsT[ti], s0, s1, &co);
            rows++;
            if (cn.calls)
              sentRows++;
            if (dn != (cn.calls ? (FxU32) (4 * cn.maxS * (cn.maxT - cn.minT + 1)) : 0u)) {
              if (newWrong++ < 5)
                printf("FAIL: fmt 0x%02x width %d t %d s %d..%d: the fixed counter added %d for %d "
                       "dword(s) x %d row(s) sent\n", fmts[fi], w, rowsT[ti], s0, s1, (int) dn,
                       (int) cn.maxS, (int) (cn.maxT - cn.minT + 1));
            }
            if (cn.calls != co.calls || cn.f != co.f || cn.w != co.w || cn.addr != co.addr ||
                cn.maxS != co.maxS || cn.minT != co.minT || cn.maxT != co.maxT || cn.data != co.data) {
              if (differ++ < 5)
                printf("FAIL: fmt 0x%02x width %d t %d s %d..%d: the old block sent something else "
                       "(proc %d/%d addr %08x dwords %d rows %d..%d)\n", fmts[fi], w, rowsT[ti], s0, s1,
                       co.f, co.w, co.addr, (int) co.maxS, (int) co.minT, (int) co.maxT);
            }
            if (dold != dn)
              oldWrong++;
            if ((FxI32) dold < 0)
              oldNegative++;
          }
    }
  failures += (int) newWrong + (int) differ;
  printf("%s: the fixed counter adds 4 x the dwords sent on all %ld rows (%ld sent something)\n",
         newWrong ? "FAIL" : "ok", rows, sentRows);
  printf("%s: the old block hands the download routine the same routine, address, dwords, rows and "
         "data on all %ld rows - only the counter differs\n", differ ? "FAIL" : "ok", rows);
  printf("report: the old counter is wrong on %ld of %ld rows, negative on %ld\n", oldWrong, rows,
         oldNegative);

  /* (c) the review's witness: a 16-texel row at s0 = 48 of a 128-wide level */
  {
    static const struct { int fmt, bpt; } wit[] = { { FMT_16, 16 }, { FMT_32, 32 } };
    int i;
    for (i = 0; i < 2; i++) {
      dn = one(run_new, wit[i].fmt, 7, 0, 48, 63, &cn);
      dold = one(run_old, wit[i].fmt, 7, 0, 48, 63, &co);
      CHECK(dn == (FxU32) (16 * wit[i].bpt / 8), "witness %d bpp: fixed counter %u", wit[i].bpt, dn);
      printf("witness %d bpp: a 16-texel row at s0=48: fixed +%u, old %+d (as FxU32 %u)\n", wit[i].bpt,
             dn, (int) dold, dold);
    }
  }

  /* (d) the overlay's TEX line: gosd_stats_frame over a lightmap-updating game */
  {
    static const char *const name[2] = { "fixed", "old" };
    runner_t runner[2];
    int which;
    runner[0] = run_new;
    runner[1] = run_old;
    for (which = 0; which < 2; which++) {
      const gosd_u64 freq = 3579545u;           /* QueryPerformanceFrequency on .124's XP */
      gosd_stats_t st;
      gosd_u64 now = 1000000u;
      FxU32 texDl = 0;
      GrGC gc;
      int f, p, r, bad = 0, published = 0;
      unsigned first[4] = { 0, 0, 0, 0 };
      memset(&gc, 0, sizeof gc);
      gc.stats.texBytes = 8u << 20;             /* the level's textures, loaded first */
      gc.archDispatchProcs.texDownloadProcs = &procs;
      gosd_stats_init(&st, freq);
      for (f = 0; f < 60 * 30; f++) {           /* 30 s at 60 fps */
        static unsigned char texels[4096];
        for (p = 0; p < 8; p++)
          for (r = 0; r < 16; r++, texDl++)
            (void) runner[which](&gc, FMT_16, 0, 7, r, 48, 63, 0x00100000u, texels);
        now += freq / 60u;
        if (gosd_stats_frame(&st, now, 0, texDl, gc.stats.texBytes)) {
          if (published < 4)
            first[published] = st.texkb;
          published++;
          if (st.texkb != 4)
            bad++;
        }
      }
      if (which == 0)
        CHECK(published > 50 && bad == 0, "the fixed counter: %d of %d windows did not read TEX 4 KB",
              bad, published);
      printf("%s: %s counter through the overlay: %d window(s), TEX KB a frame %u %u %u %u ..., %d "
             "window(s) not 4\n", which == 0 ? (bad ? "FAIL" : "ok") : "report", name[which], published,
             first[0], first[1], first[2], first[3], bad);
    }
  }

  printf("%s: %d failure(s)\n", failures ? "FAILED" : "PASSED", failures);
  return failures ? 1 : 0;            /* never the count: 256 failures would exit 0 */
}
