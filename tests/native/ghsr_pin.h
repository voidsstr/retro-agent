/*
** ghsr.h - [retro3dfx HSR] a CPU-side hidden-geometry culler for the h5
** (Voodoo 4/5, VSA-100) Glide. Clean-room lane. OPT-IN: FX_GLIDE_HSR=<level>.
**
** Pure C - no Win32, no Glide headers - so retro-agent's host test
** (tests/native/test_h5_glide_hsr.c) compiles THIS file; a byte-identical copy
** lives there as tests/native/ghsr_pin.h and tests/python/test_h5_glide_hsr.py
** keeps the two equal. ghsr.c is the DLL glue (environment, hooks, stats file)
** and pins every register constant below to h3defs.h / glide.h.
**
** WHAT IT DOES
** ------------
** A coarse per-frame occlusion grid of 32x32-pixel tiles. A tile holds an
** integer UPPER bound on the depth already stored at every sample of the tile
** that the hardware can write, or GHSR_EMPTY. A triangle (or a whole strip /
** fan) is dropped only if, for EVERY tile its possible samples fall in, the
** tile is bounded and the primitive's LOWEST possible fragment depth is above
** the bound - so the chip's depth test (LESS or LEQUAL) would reject every one
** of its fragments: nothing it could write (colour, depth, stencil) is
** written. A drawn triangle becomes an "occluder" for the tiles it provably
** covers when it is opaque and depth-writing.
**
** WHY THE DIRECTION IS "LOWER = NEARER" HERE, AND HOW THAT WAS PROVEN
** -------------------------------------------------------------------
** The chip has no notion of near/far; its depth test compares the fragment's
** value with the stored value: fbzMode[7:5] = {GT, EQ, LT} (h3defs.h
** SST_ZFUNC_LT/EQ/GT), i.e. the GR_CMP_* number itself. GR_CMP_LESS (1) passes
** iff fragment < stored, LEQUAL (3) iff fragment <= stored. So under
** LESS/LEQUAL a write can only LOWER a stored value, and a fragment ABOVE the
** stored value is rejected - in Z mode and in W mode, whatever "near" means to
** the application (Glide itself names 0xFFFF the nearest Z, fxglide.h
** SST1_ZDEPTHVALUE_NEAREST; MesaFX uses GL's "0 = near" with LESS/LEQUAL and a
** clear to DepthMax - both are just numbers to the chip). On silicon: our ICD
** renders Quake II/III correctly on .124 with GL_LESS/LEQUAL passed straight
** through as GR_CMP_LESS/LEQUAL over a clear to DepthMax (fxdd.c, fxsetup.c),
** and vcr-kmd/tools/glidelab.c's fill case writes every layer through LEQUAL
** over a 0xFFFF clear - both need "pass iff fragment <= stored". Only
** LESS/LEQUAL primitives are ever tested or recorded; GREATER-family (Glide's
** native ooz convention) is left alone.
**
** Only plain Z-buffering is handled: fbzMode ENDEPTHBUFFER, no WBUFFER, no
** DEPTH_FLOAT_SEL, no ZCOMPARE_TO_ZACOLOR, zero depth bias. There the stored
** value is the iterated vertex Z (GR_PARAM_Z) itself: 20.12 fixed point at
** 16 bpp (0..65535), 28.4 at 32 bpp (0..16777215) - h3regs.h, sVz/dzdx/dzdy.
** W-buffering stores a 4.12 float of the iterated 1/oow whose exact mapping is
** not proven here: never tested, never recorded.
**
** THE HARDWARE MODEL (every assumption, and where it comes from)
** --------------------------------------------------------------
**  M1 sample point. Pixel (X, Y) is sampled at (X + 0.5, Y + 0.5) in vertex
**     space while aaCtrl's vertex offsets are 0. Proven on .124's VSA-100 by
**     our D3D HAL (vcr-kmd README: "the Voodoo samples at +0.5"; d3dprobe
**     rgb565_decode1 1024/1024 wrong -> 0). With the lower-left origin the
**     chip mirrors y about an integer (renderMode YORIGIN_TOP =
**     screen_height/sliCount - 1), so the lattice stays on half-integers.
**     Tolerance GHSR_JIT (1.0 px) on top, for a STALE aaCtrl. Its primary X/Y
**     fields (3.4 two's complement, 1/16 px) are added to every vertex
**     whether or not AA is on (VSA-100 spec L3437-3444, vcr-kmd
**     evidence/d3dplan_1112/designs/G03.md); a non-AA open never writes
**     aaCtrl (gsst.c: only when grPixelSample > 1), so a KILLED AA client
**     leaves its jitter row on every chip (vcr-kmd README, SliOffAaCtrl -
**     default off), and in SLI each chip's scan lines take that chip's
**     offset. Glide's own rows (gpci.c: the h3defs.h strings through
**     GLIDE_34GETENV) span -6/16 .. +14/16 px. The rows a 4-chip 2x/4x/8x
**     session really uses are 10/11/12 (h5SliAaLayout's 7/8/9, plus 3 in
**     gsst.c when FX_GLIDE_AA_SAMPLE is unset): +2/16 .. +14/16 px, traced on
**     .124 (vcr-kmd evidence/glidelab/aa_vendor_0930: sampleOffsetIndex
**     10/11/12; 4x chip 3 aaCtrl 0x01c2830e = X +14/16, 8x chip 3 0x1143070a
**     = Y +14/16). Rows 7-9 (FX_GLIDE_AA_SAMPLE set) reach +-6/16. So
**     GHSR_JIT = 14/16 + 2/16. (The first build had 0.25 and claimed this
**     case: a stale 4x/8x row could make it drop a visible pixel - fixed
**     2026-12-15, tests/native/test_h5_glide_hsr.c stale_aactrl_*.) The
**     price: a tile on the screen's border cannot be bounded by an occluder
**     clipped exactly to the screen edge (its outer samples may lie up to a
**     pixel outside); one reaching past the edge (a guard band) still bounds
**     it. NOT covered - they need a clean aaCtrl (vcr-kmd Diag\SliOffAaCtrl=1,
**     or a boot with no AA client since): a killed client's
**     FX_GLIDE_AA*_OFFSET_* overrides (any value up to +-4 px), and a stale
**     AA_ENABLE (aaCtrl bit 28: a killed 8x client on four chips, or any
**     two-samples-a-chip shape), which draws every triangle a second time
**     into the dead session's secondary buffers (M5).
**  M2 coverage. A pixel can be written by a triangle only if its sample lies
**     in the triangle AFTER the setup unit snaps the vertices (12.4 fixed
**     point: <= 1/16 px a coordinate). GHSR_SNAP is twice that.
**  M3 clip. Pixels outside the clip registers are never written: x in
**     [clipLeft, clipRight) exactly; y likewise with the upper-left origin.
**     With the lower-left origin the clip's y mapping is not proven, so the
**     y clip is taken as the whole screen plus one row each side.
**  M4 depth. A written depth is the plane through the SNAPPED vertices (each
**     vertex keeps its Z), evaluated at the sample, plus an error of at most
**     ghsr_err(): quantization, fixed-point gradient rounding over up to
**     2*(extent+2) DDA steps (2^-12 / 2^-4 a step), a 2^-16 relative setup
**     error on the gradient and the span, and a fixed slack. Values never
**     wrap: a primitive is only handled when [zmin - E, zmax + E] lies inside
**     [0, zMax].
**  M5 one sample a pixel: no AA (grPixelSample 1, no temporal AA, no stale
**     aaCtrl AA_ENABLE - M1), no windowed/texture-buffer rendering,
**     fullscreen, window coordinates. SLI only with FX_GLIDE_HSR_SLI=1 (SLI
**     splits scan lines between chips; each pixel still has one sample and
**     one depth).
**
** THE INVARIANT (why the grid stays true for the whole frame)
** -----------------------------------------------------------
**  I: for every bounded tile t, every writable sample s in t: stored(s) <=
**     bound[t]. A writable sample = a lattice point inside the clip (M1, M3).
**  - Recording keeps I: the occluder T is opaque and depth-writing under
**    LESS/LEQUAL with nothing that can skip a pixel's write (no alpha test,
**    chroma key, stipple, alpha mask, texture chroma key, stencil, chip
**    write mask, blending); every writable sample of t is inside T' (M2: the
**    tile's sample rectangle is inside T by GHSR_ETA, which a snap of every
**    vertex cannot cross); at each such sample the chip either writes T's
**    depth (<= the plane max over the rectangle + the snap term + E, and <=
**    zmax + E) or keeps a smaller value. bound[t] = min(bound[t], that).
**  - Every other write keeps I or empties the grid first:
**      * a primitive drawn under LESS/LEQUAL/EQUAL/NEVER, or with depth writes
**        off, can only lower a stored value (ghsr_classify "monotone");
**      * any other depth-writing state (GREATER, ALWAYS, NOTEQUAL, depth test
**        off with writes, compare-to-bias, alpha planes in the aux buffer) is
**        seen when _grValidateState sends it, BEFORE anything is drawn with
**        it, and empties the grid then;
**      * clears, LFB write locks and grLfbWriteRegion, buffer swaps, render
**        or aux buffer changes, grSstConfigPipeline, and any change of the
**        clip, origin, depth encoding, buffer addresses, pixel format, AA or
**        SLI layout empty it in ghsr.c.
**  - Dropping keeps I trivially (nothing written).
** So a dropped primitive (every writable sample s it covers has
** fragment(s) >= zmin - E > bound[t] >= stored(s)) fails the depth test at
** every sample: under LESS and under LEQUAL. Its stencil side effects are nil
** (stencil must be fully off: no enable, no write mask). That is the whole
** proof; tests/native/test_h5_glide_hsr.c checks it against a brute-force
** per-pixel model of M1-M5 with the errors pushed to their worst case.
**
** LEVEL 3: TWO TRIANGLES MAKE A QUAD
** -----------------------------------
** A quad reaches Glide as two triangles; neither covers the tiles its shared
** diagonal crosses. At level 3 two CONSECUTIVE drawn occluders that share an
** edge (both vertices bit-identical, so the setup unit snaps them alike) also
** bound the tiles inside their union - tested against the union's four outer
** edges, whose half-planes meet inside the union even when it is not convex.
** That needs one more assumption:
**  M6 watertight shared edges: a sample exactly on the snapped shared edge is
**     drawn by exactly one of the two triangles (a top-left fill rule - what
**     keeps every mesh free of cracks and double-blended seams).
** A pair's bound is the larger of the two triangles' zmax + E. Nothing may
** come between the two: any validation, reset or other primitive breaks the
** pair (ghsr_t.gen).
**
** STRIPS AND FANS
** ---------------
** A strip/fan is tested whole (every sub-triangle lies in the bounding box of
** all its vertices and above their lowest Z). A dropped one still leaves the
** setup unit as the full primitive would: ghsr_tail() names the 2 (or 3)
** last vertices to send - 3 when the dropped primitive had an odd number of
** triangles, so the strip "ping-pong" parity a following *_CONTINUE relies on
** is kept; that third vertex draws the primitive's own last (hidden) triangle.
** *_CONTINUE calls are never dropped. Sub-triangles are recorded as occluders
** only with culling disabled (the chip culls strips/fans itself, ping-pong
** sign included; that rule is not reproduced here).
*/
#ifndef GHSR_H
#define GHSR_H

#include <string.h>

/* ---- register bits: the h3defs.h / glide.h values (pinned in ghsr.c) ---- */
#define GHSR_FBZ_ENRECTCLIP        0x00000001u
#define GHSR_FBZ_ENCHROMAKEY       0x00000002u
#define GHSR_FBZ_ENSTIPPLE         0x00000004u
#define GHSR_FBZ_WBUFFER           0x00000008u
#define GHSR_FBZ_ENDEPTHBUFFER     0x00000010u
#define GHSR_FBZ_ZFUNC_SHIFT       5
#define GHSR_FBZ_ZAWRMASK          0x00000400u
#define GHSR_FBZ_ENSTIPPLEPATTERN  0x00001000u
#define GHSR_FBZ_ENALPHAMASK       0x00002000u
#define GHSR_FBZ_ENZBIAS           0x00010000u
#define GHSR_FBZ_YORIGIN           0x00020000u
#define GHSR_FBZ_ENALPHABUFFER     0x00040000u
#define GHSR_FBZ_ZCMP_ZACOLOR      0x00100000u
#define GHSR_FBZ_DEPTH_FLOAT_SEL   0x00200000u
#define GHSR_AM_ENALPHAFUNC        0x00000001u
#define GHSR_AM_ALPHAFUNC_SHIFT    1
#define GHSR_AM_ENALPHABLEND       0x00000010u
#define GHSR_SM_ENABLE             0x01000000u
#define GHSR_SM_WMASK              0x00ff0000u
#define GHSR_CR_ENCHROMARANGE      0x10000000u
#define GHSR_TC_ENCHROMAKEY_TMU    0x20000000u
#define GHSR_ZA_DEPTH              0x00ffffffu
#define GHSR_RM_3D_MODE            0x00000003u
#define GHSR_RM_32BPP              0x00000002u
#define GHSR_RM_YORIGIN_TOP        0x00007ff8u     /* SST_RM_YORIGIN_TOP: 0xFFF << 3 */
#define GHSR_CMP_NEVER             0
#define GHSR_CMP_LESS              1
#define GHSR_CMP_LEQUAL            3
#define GHSR_CMP_ALWAYS            7
#define GHSR_CULL_DISABLE          0
#define GHSR_CULL_NEGATIVE         1
#define GHSR_CULL_POSITIVE         2

/* ---- the model's constants ---------------------------------------------- */
#define GHSR_TILE_SHIFT  5
#define GHSR_TILE        (1 << GHSR_TILE_SHIFT)      /* 32x32-pixel tiles */
#define GHSR_MAXT        64                          /* tiles an axis: 2048 px */
#define GHSR_EMPTY       0x7f7f7f7f                  /* memset(0x7f): above any bound */
#define GHSR_SNAP        0.125                       /* M2: 2 x the 12.4 snap */
#define GHSR_ETA         (GHSR_SNAP * 1.4142135623730951) /* how far a snap can move an edge */
#define GHSR_JIT         1.0                         /* M1: sample-position tolerance -
                                                        a stale aaCtrl, 14/16 + 2/16 */
#define GHSR_XYGUARD     64.0                        /* vertices beyond screen+this: hands off */
#define GHSR_EPS_XY      (1.0 / 64.0)                /* our own float slack, pixels */
#define GHSR_MIN_AREA2   1.0                         /* |2*area| below this: not handled */

/* why the grid was emptied (statistics) */
#define GHSR_WHY_CLEAR   1
#define GHSR_WHY_SWAP    2
#define GHSR_WHY_STATE   3     /* a non-monotone depth-writing state was validated */
#define GHSR_WHY_SIG     4     /* clip / origin / encoding / buffers / layout changed */
#define GHSR_WHY_LFB     5
#define GHSR_WHY_OTHER   6

typedef unsigned int       ghsr_u32;
typedef unsigned long long ghsr_u64;

/* the registers and flags ghsr_classify() decides on - read by ghsr.c from
 * gc->state.shadow and the GC once _grValidateState has run */
typedef struct {
  ghsr_u32 fbzMode, alphaMode, stencilMode, chromaRange, zaColor, renderMode;
  ghsr_u32 clipLeftRight, clipBottomTop;
  ghsr_u32 auxBufferAddr, auxBufferStride;
  int zOffset;          /* gc->state.vData.zInfo.offset, bytes */
  int zEnabled;         /* zInfo.mode == GR_PARAM_ENABLE */
  int xyOffset;         /* vertexInfo.offset, bytes (Glide requires 0) */
  int pixelSample;      /* gc->grPixelSample */
  int sliCount;
  int taa;              /* _GlideRoot.environment.taaEnabled */
  int windowed, textureBuffer, windowCoords, auxBuffer;
} ghsr_regs;

typedef struct {
  ghsr_u64 frames;
  ghsr_u64 triSeen, triOff, triBack, triTested, triDropped, triRecorded;
  ghsr_u64 listSeen, listOff, listTested, listDropped, listTriDropped, listRecorded, tailVerts;
  ghsr_u64 tilesRecorded, coveredTileFrames, pairRecorded, pairTiles;
  ghsr_u64 resets[8];   /* by GHSR_WHY_* */
} ghsr_count;

/* the last drawn occluder triangle, for level 3's pairs */
typedef struct {
  int valid;
  unsigned gen;
  double x[3], y[3];    /* exactly the floats that were sent */
  double hi;            /* its zmax + E */
} ghsr_prev_t;

typedef struct {
  int level;            /* 0 off, 1 large primitives only, 2 all, 3 all + pairs */
  int merge;            /* level 3: consecutive edge-sharing occluders bound together */
  unsigned gen;         /* bumped by every reset and every validation */
  ghsr_prev_t prev;
  int minArea;          /* level 1: smallest sample-rectangle area tested, pixels */
  int allowSli;
  /* the open */
  int scrW, scrH, tilesX, tilesY;
  /* the class, decided at the last validation */
  int cull, record, lowerLeft, zIndex;
  double zMax, eAbs, eStep;
  int cx0, cx1, cy0, cy1;          /* writable pixel indices: [cx0,cx1) x [cy0,cy1) */
  ghsr_u32 sig[12];
  int sigValid;
  int lfbLock;                     /* a write lock is open: hands off */
  int tainted;                     /* the chip's sample offsets may have been moved
                                      (grEnable(GR_AA_MULTI_SAMPLE)): off until the
                                      next open */
  /* the grid */
  int dx0, dx1, dy0, dy1;          /* tiles bounded since the last reset */
  int bound[GHSR_MAXT * GHSR_MAXT];
  ghsr_count n;
} ghsr_t;

/* ---- small helpers -------------------------------------------------------- */

/* floor of a finite value |v| < 2^30 (no libm: nothing new is imported) */
static __inline int
ghsr_ifloor(double v)
{
  int i = (int) v;
  return (v < (double) i) ? i - 1 : i;
}

/* the IEEE bits say finite (not Inf/NaN) - an integer test, so -ffast-math
 * cannot fold it away */
static __inline int
ghsr_finite(float f)
{
  union { float f; ghsr_u32 u; } b;
  b.f = f;
  return ((b.u >> 23) & 0xffu) != 0xffu;
}

static __inline double
ghsr_absd(double v)
{
  return v < 0.0 ? -v : v;
}

/* the depth error bound (M4) for a primitive with Z span `span`, plane
 * gradient |dz/dx| + |dz/dy| = `grad` and screen extent `ext` pixels */
static __inline double
ghsr_err(const ghsr_t *h, double span, double grad, double ext)
{
  return h->eAbs + 2.0 * (ext + 2.0) * h->eStep + (grad * (ext + 2.0) + span) * (1.0 / 65536.0);
}

/* empty the grid (only the tiles bounded since the last reset are touched) */
static __inline void
ghsr_reset(ghsr_t *h, int why)
{
  int y;

  h->gen++;
  h->prev.valid = 0;
  if (why > 0 && why < 8)
    h->n.resets[why]++;
  if (h->dx0 > h->dx1)
    return;
  for (y = h->dy0; y <= h->dy1; y++)
    memset(&h->bound[y * GHSR_MAXT + h->dx0], 0x7f,
           (size_t) (h->dx1 - h->dx0 + 1) * sizeof(h->bound[0]));
  h->dx0 = h->dy0 = GHSR_MAXT;
  h->dx1 = h->dy1 = -1;
}

/* level 0 is "off": the structure is inert and every entry point returns 0 */
static __inline void
ghsr_init(ghsr_t *h, int level, int minArea, int allowSli)
{
  memset(h, 0, sizeof(*h));
  memset(h->bound, 0x7f, sizeof(h->bound));
  h->dx0 = h->dy0 = GHSR_MAXT;
  h->dx1 = h->dy1 = -1;
  h->level = (level < 0) ? 0 : (level > 3 ? 3 : level);
  h->merge = h->level >= 3;
  h->minArea = (minArea < 0) ? 0 : minArea;
  h->allowSli = allowSli ? 1 : 0;
}

/* a new open: the screen the grid covers. 0 = not handled (HSR idle). */
static __inline int
ghsr_screen(ghsr_t *h, int w, int hgt)
{
  memset(h->bound, 0x7f, sizeof(h->bound));
  h->dx0 = h->dy0 = GHSR_MAXT;
  h->dx1 = h->dy1 = -1;
  h->sigValid = 0;
  h->cull = h->record = 0;
  h->lfbLock = 0;
  h->tainted = 0;
  if (w <= 0 || hgt <= 0 || w > GHSR_MAXT * GHSR_TILE || hgt > GHSR_MAXT * GHSR_TILE) {
    h->scrW = h->scrH = h->tilesX = h->tilesY = 0;
    return 0;
  }
  h->scrW = w;
  h->scrH = hgt;
  h->tilesX = (w + GHSR_TILE - 1) >> GHSR_TILE_SHIFT;
  h->tilesY = (hgt + GHSR_TILE - 1) >> GHSR_TILE_SHIFT;
  return 1;
}

/* ---- the state: called after every _grValidateState ---------------------- */

/* Writes from the state just validated can only lower stored depths
 * ("monotone"): no depth writes, or a depth test that never passes a greater
 * fragment, against the stored value, into a depth (not alpha) aux buffer. */
static __inline int
ghsr_monotone(ghsr_u32 fbz)
{
  const ghsr_u32 zf = (fbz >> GHSR_FBZ_ZFUNC_SHIFT) & 7u;

  if (!(fbz & GHSR_FBZ_ZAWRMASK))
    return 1;
  return (fbz & GHSR_FBZ_ENDEPTHBUFFER) &&
         !(fbz & (GHSR_FBZ_ZCMP_ZACOLOR | GHSR_FBZ_ENALPHABUFFER)) &&
         zf < 4u;                 /* NEVER, LESS, EQUAL, LEQUAL: no GT bit */
}

/* Decide what the next primitives may do, and empty the grid when the state
 * just validated could raise a stored depth or moved the frame under it.
 * Returns the GHSR_WHY_* of a reset, 0 if none. */
static __inline int
ghsr_classify(ghsr_t *h, const ghsr_regs *r)
{
  const ghsr_u32 fbz = r->fbzMode;
  const ghsr_u32 zf = (fbz >> GHSR_FBZ_ZFUNC_SHIFT) & 7u;
  const ghsr_u32 af = (r->alphaMode >> GHSR_AM_ALPHAFUNC_SHIFT) & 7u;
  ghsr_u32 sig[12];
  int why = 0, i, cull, rec, is32;

  h->gen++;                       /* a pair never spans a validation */
  h->prev.valid = 0;

  sig[0] = fbz & (GHSR_FBZ_YORIGIN | GHSR_FBZ_WBUFFER | GHSR_FBZ_DEPTH_FLOAT_SEL |
                  GHSR_FBZ_ENRECTCLIP);
  sig[1] = r->renderMode & (GHSR_RM_3D_MODE | GHSR_RM_YORIGIN_TOP);
  sig[2] = r->clipLeftRight;
  sig[3] = r->clipBottomTop;
  sig[4] = r->auxBufferAddr;
  sig[5] = r->auxBufferStride;
  sig[6] = (ghsr_u32) r->pixelSample;
  sig[7] = (ghsr_u32) r->sliCount;
  sig[8] = (ghsr_u32) ((r->textureBuffer ? 1 : 0) | (r->windowed ? 2 : 0) |
                       (r->taa ? 4 : 0) | (r->auxBuffer ? 8 : 0));
  sig[9] = (ghsr_u32) h->scrW;
  sig[10] = (ghsr_u32) h->scrH;
  sig[11] = 0;

  if (!ghsr_monotone(fbz))
    why = GHSR_WHY_STATE;
  else if (!h->sigValid)
    why = GHSR_WHY_SIG;
  else
    for (i = 0; i < 12; i++)      /* (no memcmp: the DLL must import nothing new) */
      if (sig[i] != h->sig[i]) {
        why = GHSR_WHY_SIG;
        break;
      }
  if (why)
    ghsr_reset(h, why);
  for (i = 0; i < 12; i++)
    h->sig[i] = sig[i];
  h->sigValid = 1;

  is32 = (r->renderMode & GHSR_RM_3D_MODE) == GHSR_RM_32BPP;
  h->zMax = is32 ? 16777215.0 : 65535.0;
  h->eStep = is32 ? (1.0 / 16.0) : (1.0 / 4096.0);       /* 28.4 / 20.12 */
  h->eAbs = 3.0 + (h->zMax + 1.0) * (1.0 / 1048576.0);
  h->lowerLeft = (fbz & GHSR_FBZ_YORIGIN) != 0;

  /* M3: writable pixel indices */
  h->cx0 = (int) ((r->clipLeftRight >> 16) & 0xfffu);
  h->cx1 = (int) (r->clipLeftRight & 0xfffu);
  h->cy0 = (int) ((r->clipBottomTop >> 16) & 0xfffu);
  h->cy1 = (int) (r->clipBottomTop & 0xfffu);
  if (h->cx1 > h->scrW) h->cx1 = h->scrW;
  if (h->cy1 > h->scrH) h->cy1 = h->scrH;
  if (h->lowerLeft) {
    h->cy0 = -1;
    h->cy1 = h->scrH + 1;
  }

  cull = h->level > 0 && h->scrW > 0 && !h->tainted &&
         ghsr_monotone(fbz) &&
         (fbz & GHSR_FBZ_ENDEPTHBUFFER) &&
         (fbz & GHSR_FBZ_ENRECTCLIP) &&
         !(fbz & (GHSR_FBZ_WBUFFER | GHSR_FBZ_DEPTH_FLOAT_SEL | GHSR_FBZ_ZCMP_ZACOLOR)) &&
         (zf == GHSR_CMP_LESS || zf == GHSR_CMP_LEQUAL) &&
         (!(fbz & GHSR_FBZ_ENZBIAS) || (r->zaColor & GHSR_ZA_DEPTH) == 0) &&
         (r->stencilMode & (GHSR_SM_ENABLE | GHSR_SM_WMASK)) == 0 &&
         r->zEnabled && r->xyOffset == 0 &&
         r->zOffset >= 8 && r->zOffset <= 252 && (r->zOffset & 3) == 0 &&
         r->pixelSample <= 1 && !r->taa &&
         (r->sliCount <= 1 || h->allowSli) &&
         !r->windowed && !r->textureBuffer && r->windowCoords && r->auxBuffer &&
         h->cx0 < h->cx1 && h->cy0 < h->cy1;
  rec = cull &&
        (fbz & GHSR_FBZ_ZAWRMASK) &&
        !(fbz & (GHSR_FBZ_ENCHROMAKEY | GHSR_FBZ_ENSTIPPLE | GHSR_FBZ_ENSTIPPLEPATTERN |
                 GHSR_FBZ_ENALPHAMASK)) &&
        (!(r->alphaMode & GHSR_AM_ENALPHAFUNC) || af == GHSR_CMP_ALWAYS) &&
        !(r->alphaMode & GHSR_AM_ENALPHABLEND) &&
        !(r->chromaRange & GHSR_CR_ENCHROMARANGE);
  h->cull = cull ? 1 : 0;
  h->record = rec ? 1 : 0;
  h->zIndex = r->zOffset >> 2;
  return why;
}

/* ---- the geometry ------------------------------------------------------- */

/* one triangle, ready for the tests (double: x87 in the DLL, exact enough) */
typedef struct {
  double x[3], y[3], z[3];
  double xmin, xmax, ymin, ymax, zmin, zmax;
  double s2;            /* twice the signed area, Glide's own sign (_grTriCull) */
  double gx, gy;        /* the plane's gradient */
  double lmax;          /* longest edge, |dx| + |dy| (>= its length) */
} ghsr_tri_t;

static __inline void
ghsr_bbox3(ghsr_tri_t *t)
{
  int i;
  t->xmin = t->xmax = t->x[0];
  t->ymin = t->ymax = t->y[0];
  t->zmin = t->zmax = t->z[0];
  for (i = 1; i < 3; i++) {
    if (t->x[i] < t->xmin) t->xmin = t->x[i];
    if (t->x[i] > t->xmax) t->xmax = t->x[i];
    if (t->y[i] < t->ymin) t->ymin = t->y[i];
    if (t->y[i] > t->ymax) t->ymax = t->y[i];
    if (t->z[i] < t->zmin) t->zmin = t->z[i];
    if (t->z[i] > t->zmax) t->zmax = t->z[i];
  }
}

/* area, gradient, longest edge. 0 = degenerate (not handled). */
static __inline int
ghsr_plane(ghsr_tri_t *t)
{
  const double ux = t->x[1] - t->x[0], uy = t->y[1] - t->y[0], uz = t->z[1] - t->z[0];
  const double vx = t->x[2] - t->x[0], vy = t->y[2] - t->y[0], vz = t->z[2] - t->z[0];
  const double wx = t->x[2] - t->x[1], wy = t->y[2] - t->y[1];
  double l;

  t->s2 = ux * vy - vx * uy;
  if (ghsr_absd(t->s2) < GHSR_MIN_AREA2)
    return 0;
  t->gx = (uz * vy - vz * uy) / t->s2;
  t->gy = (ux * vz - vx * uz) / t->s2;
  t->lmax = ghsr_absd(ux) + ghsr_absd(uy);
  l = ghsr_absd(vx) + ghsr_absd(vy);
  if (l > t->lmax) t->lmax = l;
  l = ghsr_absd(wx) + ghsr_absd(wy);
  if (l > t->lmax) t->lmax = l;
  return 1;
}

/* ---- the hot path: floats only ---------------------------------------------
 * Every primitive gets this much: SSE1 compares and cvttss2si. (A double to
 * int conversion costs an x87 control-word switch on a Pentium III/Athlon -
 * the doubles below are only reached by the few primitives that can matter.) */
typedef struct { float xmin, xmax, ymin, ymax, zmin, zmax; } ghsr_box;

static __inline int
ghsr_ifloorf(float v)
{
  int i = (int) v;
  return (v < (float) i) ? i - 1 : i;
}

/* grow the box by one vertex; 0 = a value is not finite */
static __inline int
ghsr_box_add(const ghsr_t *h, ghsr_box *b, const float *v, int first)
{
  const float x = v[0], y = v[1], z = v[h->zIndex];
  if (!ghsr_finite(x) || !ghsr_finite(y) || !ghsr_finite(z))
    return 0;
  if (first) {
    b->xmin = b->xmax = x;
    b->ymin = b->ymax = y;
    b->zmin = b->zmax = z;
    return 1;
  }
  if (x < b->xmin) b->xmin = x;
  if (x > b->xmax) b->xmax = x;
  if (y < b->ymin) b->ymin = y;
  if (y > b->ymax) b->ymax = y;
  if (z < b->zmin) b->zmin = z;
  if (z > b->zmax) b->zmax = z;
  return 1;
}

/* inside the handled range: near the screen (guard band), 0 <= z <= zMax */
static __inline int
ghsr_box_ok(const ghsr_t *h, const ghsr_box *b)
{
  return b->xmin >= (float) -GHSR_XYGUARD && b->xmax <= (float) (h->scrW + GHSR_XYGUARD) &&
         b->ymin >= (float) -GHSR_XYGUARD && b->ymax <= (float) (h->scrH + GHSR_XYGUARD) &&
         b->zmin >= 0.0f && b->zmax <= (float) h->zMax;
}

/* The pixel indices whose samples a primitive with this box can write
 * (M1-M3), clipped. 0 = none. GHSR_EPS_XY (1/64 px) covers float rounding
 * here: coordinates within the guard band have ulps under 1/2048 px. */
static __inline int
ghsr_samples(const ghsr_t *h, const ghsr_box *b, int *sx0, int *sx1, int *sy0, int *sy1)
{
  const float lo = (float) (GHSR_SNAP + 0.5 + GHSR_JIT + GHSR_EPS_XY);  /* X + .5 + J >= min - snap */
  const float hi = (float) (GHSR_SNAP - 0.5 + GHSR_JIT + GHSR_EPS_XY);  /* X + .5 - J <= max + snap */
  int x0 = ghsr_ifloorf(b->xmin - lo) + 1, x1 = ghsr_ifloorf(b->xmax + hi);
  int y0 = ghsr_ifloorf(b->ymin - lo) + 1, y1 = ghsr_ifloorf(b->ymax + hi);

  if (x0 < h->cx0) x0 = h->cx0;
  if (x1 > h->cx1 - 1) x1 = h->cx1 - 1;
  if (y0 < h->cy0) y0 = h->cy0;
  if (y1 > h->cy1 - 1) y1 = h->cy1 - 1;
  if (x0 > x1 || y0 > y1)
    return 0;
  *sx0 = x0; *sx1 = x1; *sy0 = y0; *sy1 = y1;
  return 1;
}

/* the first tile is bounded below the lowest vertex Z: the only primitives
 * worth the full (double) test */
static __inline int
ghsr_quick(const ghsr_t *h, int sx0, int sy0, float zmin)
{
  if (sx0 < 0 || sy0 < 0 ||
      (sx0 >> GHSR_TILE_SHIFT) >= h->tilesX || (sy0 >> GHSR_TILE_SHIFT) >= h->tilesY)
    return 0;
  return h->bound[(sy0 >> GHSR_TILE_SHIFT) * GHSR_MAXT + (sx0 >> GHSR_TILE_SHIFT)] <
         ghsr_ifloorf(zmin);
}

/* the doubles of one triangle whose vertices passed ghsr_box_add */
static __inline void
ghsr_fill(const ghsr_t *h, ghsr_tri_t *t, const float *a, const float *b, const float *c)
{
  const float *v[3];
  int i;
  v[0] = a; v[1] = b; v[2] = c;
  for (i = 0; i < 3; i++) {
    t->x[i] = v[i][0];
    t->y[i] = v[i][1];
    t->z[i] = v[i][h->zIndex];
  }
  ghsr_bbox3(t);
}

/* both, for the record passes: 0 = not finite / out of range */
static __inline int
ghsr_load(const ghsr_t *h, ghsr_tri_t *t, const float *a, const float *b, const float *c)
{
  ghsr_box bx;
  if (!ghsr_box_add(h, &bx, a, 1) || !ghsr_box_add(h, &bx, b, 0) ||
      !ghsr_box_add(h, &bx, c, 0) || !ghsr_box_ok(h, &bx))
    return 0;
  ghsr_fill(h, t, a, b, c);
  return 1;
}

/* 1 = every writable sample in pixels [sx0..sx1] x [sy0..sy1] sits in a tile
 * whose bound is below `lo` (an integer: the lowest possible fragment). */
static __inline int
ghsr_tiles_below(const ghsr_t *h, int sx0, int sx1, int sy0, int sy1, int lo)
{
  int tx, ty, tx0, tx1, ty1;

  if (sx0 < 0 || sy0 < 0)
    return 0;                    /* the row/column outside the grid is never bounded */
  tx0 = sx0 >> GHSR_TILE_SHIFT;
  tx1 = sx1 >> GHSR_TILE_SHIFT;
  ty1 = sy1 >> GHSR_TILE_SHIFT;
  if (tx1 >= h->tilesX || ty1 >= h->tilesY)
    return 0;
  for (ty = sy0 >> GHSR_TILE_SHIFT; ty <= ty1; ty++) {
    const int *row = &h->bound[ty * GHSR_MAXT];
    for (tx = tx0; tx <= tx1; tx++)
      if (row[tx] >= lo)
        return 0;
  }
  return 1;
}

/* the integer below every fragment of a primitive whose lowest vertex Z is
 * zmin and whose error is e; -1 = not handled (could wrap/clamp) */
static __inline int
ghsr_lowest(const ghsr_t *h, double zmin, double zmax, double e)
{
  const double lo = zmin - e;
  if (!(lo > 0.0) || !(zmax + e < h->zMax))
    return -1;
  return ghsr_ifloor(lo - (zmin * (1.0 / 1048576.0) + (1.0 / 1024.0)));
}

/* Record a drawn triangle as an occluder of every tile it provably covers.
 * Returns the number of tiles it bounded. */
static __inline int
ghsr_record_tri(ghsr_t *h, const ghsr_tri_t *t)
{
  double ea[3], eb[3], ec[3], need[3], e, den, dsnap, span, ext, s;
  int i, tx, ty, tx0, tx1, ty0, ty1, recorded = 0;

  span = t->zmax - t->zmin;
  ext = t->xmax - t->xmin;
  if (t->ymax - t->ymin > ext) ext = t->ymax - t->ymin;
  /* it must be able to hold one tile's samples at all */
  if (t->xmax - t->xmin < 2.0 * GHSR_ETA || t->ymax - t->ymin < 2.0 * GHSR_ETA)
    return 0;
  e = ghsr_err(h, span, ghsr_absd(t->gx) + ghsr_absd(t->gy), ext);
  if (!(t->zmin - e >= 0.0))
    return 0;                    /* a fragment could wrap below 0 */
  /* the snap term: |P'(s) - P(s)| for a sample s inside both triangles */
  den = ghsr_absd(t->s2) - 4.0 * GHSR_ETA * t->lmax - 4.0 * GHSR_ETA * GHSR_ETA;
  if (!(den >= 0.5 * ghsr_absd(t->s2)))
    return 0;
  dsnap = span * (9.0 * GHSR_ETA * t->lmax + 8.0 * GHSR_ETA * GHSR_ETA) / den;

  /* edges v_i -> v_i+1, interior positive: a x + b y + c > 0 */
  s = t->s2 > 0.0 ? 1.0 : -1.0;
  for (i = 0; i < 3; i++) {
    const int j = (i + 1) % 3;
    const double dx = t->x[j] - t->x[i], dy = t->y[j] - t->y[i];
    ea[i] = -dy * s;
    eb[i] = dx * s;
    ec[i] = (dy * t->x[i] - dx * t->y[i]) * s;
    need[i] = (GHSR_ETA + GHSR_EPS_XY) * (ghsr_absd(ea[i]) + ghsr_absd(eb[i]));
  }

  /* candidate tiles: those whose sample rectangle can sit inside the bbox */
  tx0 = ghsr_ifloor(t->xmin) >> GHSR_TILE_SHIFT;
  tx1 = ghsr_ifloor(t->xmax) >> GHSR_TILE_SHIFT;
  ty0 = ghsr_ifloor(t->ymin) >> GHSR_TILE_SHIFT;
  ty1 = ghsr_ifloor(t->ymax) >> GHSR_TILE_SHIFT;
  if (tx0 < 0) tx0 = 0;
  if (ty0 < 0) ty0 = 0;
  if (tx1 > h->tilesX - 1) tx1 = h->tilesX - 1;
  if (ty1 > h->tilesY - 1) ty1 = h->tilesY - 1;

  for (ty = ty0; ty <= ty1; ty++) {
    int py0 = ty << GHSR_TILE_SHIFT, py1 = py0 + GHSR_TILE;
    double ry0, ry1;
    if (py0 < h->cy0) py0 = h->cy0;
    if (py1 > h->cy1) py1 = h->cy1;
    if (py0 >= py1)
      continue;
    ry0 = py0 + 0.5 - GHSR_JIT;
    ry1 = py1 - 0.5 + GHSR_JIT;
    if (ry0 < t->ymin + GHSR_ETA || ry1 > t->ymax - GHSR_ETA)
      continue;
    for (tx = tx0; tx <= tx1; tx++) {
      int px0 = tx << GHSR_TILE_SHIFT, px1 = px0 + GHSR_TILE, b, k;
      double rx0, rx1, hi;
      if (px0 < h->cx0) px0 = h->cx0;
      if (px1 > h->cx1) px1 = h->cx1;
      if (px0 >= px1)
        continue;
      rx0 = px0 + 0.5 - GHSR_JIT;
      rx1 = px1 - 0.5 + GHSR_JIT;
      if (rx0 < t->xmin + GHSR_ETA || rx1 > t->xmax - GHSR_ETA)
        continue;
      /* the rectangle is inside every edge by ETA (its worst corner) */
      for (k = 0; k < 3; k++) {
        const double cx = ea[k] >= 0.0 ? rx0 : rx1, cy = eb[k] >= 0.0 ? ry0 : ry1;
        if (ea[k] * cx + eb[k] * cy + ec[k] < need[k])
          break;
      }
      if (k < 3)
        continue;
      /* the plane's highest value on the rectangle, plus the snap term */
      hi = t->z[0] + t->gx * ((t->gx >= 0.0 ? rx1 : rx0) - t->x[0]) +
                     t->gy * ((t->gy >= 0.0 ? ry1 : ry0) - t->y[0]) + dsnap;
      if (hi > t->zmax)
        hi = t->zmax;
      hi += e;
      b = ghsr_ifloor(hi + (t->zmax * (1.0 / 1048576.0) + (1.0 / 1024.0))) + 1;
      if (b < h->bound[ty * GHSR_MAXT + tx]) {
        h->bound[ty * GHSR_MAXT + tx] = b;
        if (tx < h->dx0) h->dx0 = tx;
        if (tx > h->dx1) h->dx1 = tx;
        if (ty < h->dy0) h->dy0 = ty;
        if (ty > h->dy1) h->dy1 = ty;
      }
      recorded++;
    }
  }
  h->n.tilesRecorded += (ghsr_u64) recorded;
  return recorded;
}

/* Level 3: t and the previous drawn occluder share an edge - bound the tiles
 * inside their union. Returns the number of tiles bounded. */
static __inline int
ghsr_record_pair(ghsr_t *h, const ghsr_tri_t *t, const ghsr_prev_t *p, double hiT)
{
  double qx[4], qy[4], ea[4], eb[4], ec[4], need[4], area2, s, dx, dy, l1, sa, sb, hi;
  double xmin, xmax, ymin, ymax;
  int i, j, k, l, i1 = -1, i2 = -1, j1 = -1, j2 = -1, shared = 0, tx, ty, tx0, tx1, ty0, ty1;
  int recorded = 0;

  for (i = 0; i < 3; i++)
    for (j = 0; j < 3; j++)
      if (p->x[i] == t->x[j] && p->y[i] == t->y[j]) {
        if (shared == 0) { i1 = i; j1 = j; }
        else if (shared == 1) { i2 = i; j2 = j; }
        shared++;
      }
  if (shared != 2 || i1 == i2 || j1 == j2)
    return 0;
  k = 3 - i1 - i2;
  l = 3 - j1 - j2;
  /* A and B strictly on opposite sides of the shared edge, by more than any
   * snap can move them: the union stays the simple quad A S1 B S2 */
  dx = p->x[i2] - p->x[i1];
  dy = p->y[i2] - p->y[i1];
  l1 = ghsr_absd(dx) + ghsr_absd(dy);
  sa = dx * (p->y[k] - p->y[i1]) - dy * (p->x[k] - p->x[i1]);
  sb = dx * (t->y[l] - p->y[i1]) - dy * (t->x[l] - p->x[i1]);
  if (!(sa * sb < 0.0) || ghsr_absd(sa) < 3.0 * GHSR_ETA * l1 || ghsr_absd(sb) < 3.0 * GHSR_ETA * l1)
    return 0;
  qx[0] = p->x[k];  qy[0] = p->y[k];
  qx[1] = p->x[i1]; qy[1] = p->y[i1];
  qx[2] = t->x[l];  qy[2] = t->y[l];
  qx[3] = p->x[i2]; qy[3] = p->y[i2];
  area2 = 0.0;
  for (i = 0; i < 4; i++)
    area2 += qx[i] * qy[(i + 1) & 3] - qx[(i + 1) & 3] * qy[i];
  if (ghsr_absd(area2) < GHSR_MIN_AREA2)
    return 0;
  s = area2 > 0.0 ? 1.0 : -1.0;
  xmin = xmax = qx[0];
  ymin = ymax = qy[0];
  for (i = 0; i < 4; i++) {
    const int n1 = (i + 1) & 3;
    const double ex = qx[n1] - qx[i], ey = qy[n1] - qy[i];
    /* the y-down/up orientation does not matter: interior is positive */
    ea[i] = -ey * s;
    eb[i] = ex * s;
    ec[i] = (ey * qx[i] - ex * qy[i]) * s;
    need[i] = (GHSR_ETA + GHSR_EPS_XY) * (ghsr_absd(ea[i]) + ghsr_absd(eb[i]));
    if (qx[i] < xmin) xmin = qx[i];
    if (qx[i] > xmax) xmax = qx[i];
    if (qy[i] < ymin) ymin = qy[i];
    if (qy[i] > ymax) ymax = qy[i];
  }
  if (xmax - xmin < GHSR_TILE - 1 || ymax - ymin < GHSR_TILE - 1)
    return 0;
  hi = p->hi > hiT ? p->hi : hiT;
  {
    const double zm = hi;
    const int b0 = ghsr_ifloor(hi + (zm * (1.0 / 1048576.0) + (1.0 / 1024.0))) + 1;

    tx0 = ghsr_ifloor(xmin) >> GHSR_TILE_SHIFT;
    tx1 = ghsr_ifloor(xmax) >> GHSR_TILE_SHIFT;
    ty0 = ghsr_ifloor(ymin) >> GHSR_TILE_SHIFT;
    ty1 = ghsr_ifloor(ymax) >> GHSR_TILE_SHIFT;
    if (tx0 < 0) tx0 = 0;
    if (ty0 < 0) ty0 = 0;
    if (tx1 > h->tilesX - 1) tx1 = h->tilesX - 1;
    if (ty1 > h->tilesY - 1) ty1 = h->tilesY - 1;
    for (ty = ty0; ty <= ty1; ty++) {
      int py0 = ty << GHSR_TILE_SHIFT, py1 = py0 + GHSR_TILE;
      double ry0, ry1;
      if (py0 < h->cy0) py0 = h->cy0;
      if (py1 > h->cy1) py1 = h->cy1;
      if (py0 >= py1)
        continue;
      ry0 = py0 + 0.5 - GHSR_JIT;
      ry1 = py1 - 0.5 + GHSR_JIT;
      if (ry0 < ymin + GHSR_ETA || ry1 > ymax - GHSR_ETA)
        continue;
      for (tx = tx0; tx <= tx1; tx++) {
        int px0 = tx << GHSR_TILE_SHIFT, px1 = px0 + GHSR_TILE, e;
        double rx0, rx1;
        if (px0 < h->cx0) px0 = h->cx0;
        if (px1 > h->cx1) px1 = h->cx1;
        if (px0 >= px1)
          continue;
        rx0 = px0 + 0.5 - GHSR_JIT;
        rx1 = px1 - 0.5 + GHSR_JIT;
        if (rx0 < xmin + GHSR_ETA || rx1 > xmax - GHSR_ETA)
          continue;
        for (e = 0; e < 4; e++) {
          const double cx = ea[e] >= 0.0 ? rx0 : rx1, cy = eb[e] >= 0.0 ? ry0 : ry1;
          if (ea[e] * cx + eb[e] * cy + ec[e] < need[e])
            break;
        }
        if (e < 4)
          continue;
        if (b0 < h->bound[ty * GHSR_MAXT + tx]) {
          h->bound[ty * GHSR_MAXT + tx] = b0;
          if (tx < h->dx0) h->dx0 = tx;
          if (tx > h->dx1) h->dx1 = tx;
          if (ty < h->dy0) h->dy0 = ty;
          if (ty > h->dy1) h->dy1 = ty;
        }
        recorded++;
      }
    }
  }
  h->n.pairTiles += (ghsr_u64) recorded;
  return recorded;
}

/* A drawn, record-eligible triangle: bound what it covers alone, and at
 * level 3 what it covers together with `prev`. Becomes the new previous.
 * Returns 1 if it bounded any tile. */
static __inline int
ghsr_occluder(ghsr_t *h, const ghsr_tri_t *t, const ghsr_prev_t *prev)
{
  double e, ext;
  int got = 0, i;

  ext = t->xmax - t->xmin;
  if (t->ymax - t->ymin > ext) ext = t->ymax - t->ymin;
  e = ghsr_err(h, t->zmax - t->zmin, ghsr_absd(t->gx) + ghsr_absd(t->gy), ext);
  if (!(t->zmin - e >= 0.0)) {
    h->prev.valid = 0;           /* a fragment could wrap below 0: no claim, no pair */
    return 0;
  }
  if (t->xmax - t->xmin >= GHSR_TILE - 1 && t->ymax - t->ymin >= GHSR_TILE - 1 &&
      ghsr_record_tri(h, t) > 0)
    got = 1;
  if (h->merge) {
    if (prev->valid && prev->gen == h->gen && ghsr_record_pair(h, t, prev, t->zmax + e) > 0) {
      h->n.pairRecorded++;
      got = 1;
    }
    for (i = 0; i < 3; i++) {
      h->prev.x[i] = t->x[i];
      h->prev.y[i] = t->y[i];
    }
    h->prev.hi = t->zmax + e;
    h->prev.gen = h->gen;
    h->prev.valid = 1;
  }
  return got;
}

/* Glide's own cull decision for an independent triangle (_grTriCull, same
 * area formula): 1 = drawn. Only a clear sign is trusted. */
static __inline int
ghsr_drawn(const ghsr_tri_t *t, int cullMode)
{
  if (cullMode == GHSR_CULL_DISABLE)
    return 1;
  if (ghsr_absd(t->s2) < 1.0)
    return 0;
  return (cullMode == GHSR_CULL_NEGATIVE) ? (t->s2 > 0.0) : (t->s2 < 0.0);
}

/* ---- the entry points ------------------------------------------------------- */

/* An independent triangle is about to be set up. 1 = it is provably hidden:
 * do not send it. 0 = send it; when `recordOk` (ghsr.c's draw-time checks)
 * and the state allow, it was recorded as an occluder. */
static __inline int
ghsr_tri(ghsr_t *h, const float *a, const float *b, const float *c, int cullMode, int recordOk)
{
  ghsr_tri_t t;
  ghsr_prev_t prev;
  ghsr_box bx;
  int sx0, sx1, sy0, sy1, lo, tested, quick, mayRecord;

  if (h->level <= 0)
    return 0;
  h->n.triSeen++;
  prev = h->prev;                /* a pair only with the triangle right before */
  h->prev.valid = 0;
  if (!h->cull || h->lfbLock) {
    h->n.triOff++;
    return 0;
  }
  if (!ghsr_box_add(h, &bx, a, 1) || !ghsr_box_add(h, &bx, b, 0) ||
      !ghsr_box_add(h, &bx, c, 0) || !ghsr_box_ok(h, &bx))
    return 0;
  if (!ghsr_samples(h, &bx, &sx0, &sx1, &sy0, &sy1))
    return 0;                    /* writes no sample: nothing to prove, leave it */
  if (cullMode != GHSR_CULL_DISABLE) {
    /* Glide's own cull (_grTriCull, its float formula) is about to discard a
     * back face or a zero area: no test, no record. A different guess here is
     * harmless either way - it only adds or skips a test. */
    const float area = (a[0] - b[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (a[1] - b[1]);
    if (!(cullMode == GHSR_CULL_NEGATIVE ? area > 0.0f : area < 0.0f)) {
      h->n.triBack++;
      return 0;
    }
  }

  tested = h->level >= 2 || (sx1 - sx0 + 1) * (sy1 - sy0 + 1) >= h->minArea;
  if (tested)
    h->n.triTested++;
  quick = tested && ghsr_quick(h, sx0, sy0, bx.zmin);
  mayRecord = h->record && recordOk &&
              (h->merge || (bx.xmax - bx.xmin >= GHSR_TILE - 1 && bx.ymax - bx.ymin >= GHSR_TILE - 1));
  if (!quick && !mayRecord)
    return 0;                    /* the common case: no double is touched */
  ghsr_fill(h, &t, a, b, c);
  if (!ghsr_plane(&t))
    return 0;

  /* the occludee test */
  if (quick) {
    const double grad = ghsr_absd(t.gx) + ghsr_absd(t.gy);
    double ext = t.xmax - t.xmin;
    if (t.ymax - t.ymin > ext) ext = t.ymax - t.ymin;
    if (grad <= h->zMax) {
      lo = ghsr_lowest(h, t.zmin, t.zmax, ghsr_err(h, t.zmax - t.zmin, grad, ext));
      if (lo >= 0 && ghsr_tiles_below(h, sx0, sx1, sy0, sy1, lo)) {
        h->n.triDropped++;
        return 1;
      }
    }
  }

  /* the occluder record */
  if (mayRecord && ghsr_drawn(&t, cullMode) && ghsr_occluder(h, &t, &prev))
    h->n.triRecorded++;
  return 0;
}

/* which vertices to send for a dropped strip/fan of n >= 3 vertices so the
 * setup unit ends as the whole primitive would have left it (vertex registers
 * and strip parity): returns 2 or 3 and fills idx[] */
static __inline int
ghsr_tail(int fan, int n, int idx[3])
{
  const int odd = ((n - 2) & 1) != 0;   /* triangles the primitive draws, mod 2 */
  if (fan) {
    idx[0] = 0;
    if (odd) { idx[1] = n - 2; idx[2] = n - 1; return 3; }
    idx[1] = n - 1;
    return 2;
  }
  if (odd) { idx[0] = n - 3; idx[1] = n - 2; idx[2] = n - 1; return 3; }
  idx[0] = n - 2; idx[1] = n - 1;
  return 2;
}

/* vertex i of a Glide vertex list (mode 1: an array of pointers; mode 0:
 * contiguous, strideF floats apart) */
static __inline const float *
ghsr_vtx(const void *pointers, int ptrArray, int strideF, int i)
{
  return ptrArray ? ((const float *const *) pointers)[i]
                  : (const float *) pointers + (long) i * strideF;
}

/* A strip (fan = 0) or fan (fan = 1) of `count` vertices, BEGIN packet
 * (`cont` = 0) or *_CONTINUE (`cont` = 1). 1 = the whole primitive is provably
 * hidden: send only ghsr_tail()'s vertices. */
static __inline int
ghsr_list(ghsr_t *h, int fan, int cont, int count, const void *pointers, int ptrArray,
          int strideF, int cullMode, int recordOk)
{
  ghsr_tri_t t;
  ghsr_prev_t prev;
  ghsr_box bx;
  double grad = 0.0;
  int i, sx0, sx1, sy0, sy1, lo, handled = 1;

  if (h->level <= 0)
    return 0;
  h->n.listSeen++;
  prev = h->prev;
  h->prev.valid = 0;
  if (!h->cull || h->lfbLock) {
    h->n.listOff++;
    return 0;
  }
  if (cont || count < 3)
    return 0;

  /* the whole primitive's box and Z range, floats only */
  for (i = 0; i < count && handled; i++)
    handled = ghsr_box_add(h, &bx, ghsr_vtx(pointers, ptrArray, strideF, i), i == 0);
  handled = handled && ghsr_box_ok(h, &bx);

  if (handled && ghsr_samples(h, &bx, &sx0, &sx1, &sy0, &sy1) &&
      (h->level >= 2 || (sx1 - sx0 + 1) * (sy1 - sy0 + 1) >= h->minArea)) {
    h->n.listTested++;
    if (ghsr_quick(h, sx0, sy0, bx.zmin)) {
      int ok = 1;
      double ext;
      /* every sub-triangle well-formed; the worst gradient bounds the error */
      for (i = 0; i + 2 < count && ok; i++) {
        ghsr_fill(h, &t, ghsr_vtx(pointers, ptrArray, strideF, fan ? 0 : i),
                  ghsr_vtx(pointers, ptrArray, strideF, i + 1),
                  ghsr_vtx(pointers, ptrArray, strideF, i + 2));
        ok = ghsr_plane(&t);
        if (ok && ghsr_absd(t.gx) + ghsr_absd(t.gy) > grad)
          grad = ghsr_absd(t.gx) + ghsr_absd(t.gy);
      }
      ext = (double) bx.xmax - (double) bx.xmin;
      if ((double) bx.ymax - (double) bx.ymin > ext) ext = (double) bx.ymax - (double) bx.ymin;
      if (ok && grad <= h->zMax) {
        lo = ghsr_lowest(h, bx.zmin, bx.zmax, ghsr_err(h, (double) bx.zmax - (double) bx.zmin, grad, ext));
        if (lo >= 0 && ghsr_tiles_below(h, sx0, sx1, sy0, sy1, lo)) {
          h->n.listDropped++;
          h->n.listTriDropped += (ghsr_u64) (count - 2);
          return 1;
        }
      }
    }
  }

  /* occluders: only when the chip culls nothing (its strip/fan cull rule is
   * not reproduced here) */
  if (handled && h->record && recordOk && cullMode == GHSR_CULL_DISABLE &&
      (h->merge || (bx.xmax - bx.xmin >= GHSR_TILE - 1 && bx.ymax - bx.ymin >= GHSR_TILE - 1))) {
    for (i = 0; i + 2 < count; i++) {
      const float *a = ghsr_vtx(pointers, ptrArray, strideF, fan ? 0 : i);
      const float *b = ghsr_vtx(pointers, ptrArray, strideF, i + 1);
      const float *c = ghsr_vtx(pointers, ptrArray, strideF, i + 2);
      if (ghsr_load(h, &t, a, b, c) && ghsr_plane(&t)) {
        if (ghsr_occluder(h, &t, &prev))
          h->n.listRecorded++;
        prev = h->prev;          /* the next sub-triangle pairs with this one */
      } else {
        prev.valid = 0;
        h->prev.valid = 0;
      }
    }
  }
  return 0;
}

/* tiles bounded right now (statistics; called once a frame when counting) */
static __inline int
ghsr_covered(const ghsr_t *h)
{
  int tx, ty, n = 0;
  if (h->dx0 > h->dx1)
    return 0;
  for (ty = h->dy0; ty <= h->dy1; ty++)
    for (tx = h->dx0; tx <= h->dx1; tx++)
      if (h->bound[ty * GHSR_MAXT + tx] != GHSR_EMPTY)
        n++;
  return n;
}

#endif /* GHSR_H */
