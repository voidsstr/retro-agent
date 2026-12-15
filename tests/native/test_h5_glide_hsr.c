/* test_h5_glide_hsr.c
 *
 * OUR h5 (Voodoo 4/5) Glide's CPU-side hidden-geometry culler, FX_GLIDE_HSR
 * (fork voidsstr/retro3dfx-glide, branch retro3dfx-hsr, glide3x/h5/glide3/src/
 * ghsr.h - clean-room lane, NOT the vintage retro-3dfx Glide). The DLL glue
 * (ghsr.c) and the hook sites are pinned by tests/python/test_h5_glide_hsr.py;
 * this file compiles THE HEADER ITSELF - the true source when this checkout's
 * fork clone carries it (voodoo-cleanroom/build/retro3dfx-glide), else the
 * byte-identical pinned copy ghsr_pin.h beside this file.
 *
 * The claim under test: the culler drops a primitive ONLY if it could not have
 * written a single pixel. It is checked against a brute-force per-pixel model
 * of the chip that sits at the very edge of every assumption ghsr.h makes
 * (M1-M5 in its header):
 *   - samples at (X + 0.5 + jx, Y + 0.5 + jy), |j| = up to GHSR_JIT - or a
 *     STALE aaCtrl left by a killed AA client: four SLI chips, each drawing
 *     its band of scan lines at its own offset, from Glide's own jitter rows
 *     (the 2x/4x/8x words traced on .124: up to 14/16 px);
 *   - every vertex coordinate snapped by up to GHSR_SNAP (round, floor, ceil,
 *     a random move or the full allowance), the depth plane through the
 *     SNAPPED vertices;
 *   - occluder edges placed just past the culler's own limit beside interior
 *     tile boundaries, where its margins are thinnest;
 *   - every written depth pushed UP by the whole model error, every possible
 *     fragment of a dropped primitive pushed DOWN by it (computed here from
 *     the model's formula, independently of the culler's struct);
 *   - drawn triangles exclude samples on an edge, dropped ones include them
 *     and every sample within a snap of the triangle;
 *   - the lower-left origin's y clip shifted by -1/0/+1 rows, or mirrored;
 *   - pixels killed at random under alpha test, chroma, stipple, alpha mask,
 *     stencil, texture chroma and chip masking; non-monotone depth states
 *     (GREATER, ALWAYS, depth test off with writes, compare-to-bias, alpha
 *     planes) writing whatever they write; clears, LFB writes inside a write
 *     lock, swaps, clip and origin changes, W-buffering, bias, AA/TAA/SLI.
 * After every operation the grid's invariant is checked pixel by pixel
 * (stored depth <= the tile's bound at every writable sample of a bounded
 * tile), and every dropped primitive is checked against the stored depths.
 *
 * (a) thousands of random scenes: no dropped primitive could write a pixel,
 *     no invariant breach - for 16/24-bit depth, both origins, LESS and
 *     LEQUAL, independent triangles, strips and fans;
 * (b) it DOES drop: fully hidden triangles, quads and fans behind a
 *     full-screen occluder, at the screen border too when the occluder reaches
 *     past the edge (one clipped exactly to the screen bounds no border tile:
 *     a stale aaCtrl can put a border sample outside it); the random scenes
 *     drop hundreds; level 1 skips small primitives;
 * (c) level 0 does nothing: no drop, no record, no counter moves;
 * (d) the review of 2026-12-15: the first build's GHSR_JIT (0.25) claimed to
 *     cover a stale aaCtrl and did not - the stale_aactrl_* tests (Glide's
 *     rows rebuilt from the h3defs.h strings and matched to the aaCtrl words
 *     traced on .124, the review's dropped-but-visible triangle, the screen
 *     edge under every traced row, every recorded tile of thousands of 1024x768
 *     occluders at +-14/16 px x 64 extreme snaps, random scenes with per-chip
 *     stale offsets at levels 1-3) fail against that build and pass now;
 * and the checker has teeth: a model pushed past the culler's assumptions
 * (more jitter, per-chip offsets past the tolerance, a bigger snap), a culler
 * with its error margin removed, and a harness that forgets the clear reset
 * are each caught.
 */
#include "munit.h"
#include <stdlib.h>
#include <string.h>
#include <math.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/ghsr.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/ghsr.h"
#    define GHSR_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide ghsr.h"
#  endif
#endif
#ifndef GHSR_H
#  include "ghsr_pin.h"
#  define GHSR_FROM "pinned copy: tests/native/ghsr_pin.h"
#endif

/* ---- deterministic randomness -------------------------------------------- */
static unsigned long long rs = 0x9e3779b97f4a7c15ull;
static unsigned long long rnd(void)
{
    rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17;
    return rs;
}
static double frand(void) { return (double)(rnd() >> 11) * (1.0 / 9007199254740992.0); }
static int irand(int n) { return (int)(rnd() % (unsigned long long)n); }
static double frange(double a, double b) { return a + (b - a) * frand(); }

/* ---- the simulated chip -------------------------------------------------- */
#define SIM_MAXW 256               /* the random scenes stay within 160x120 */
#define SIM_MAXH 192
#define VF 4                       /* floats a vertex */

typedef struct {
    int W, H, lowerLeft, is32, mirror, aoff;
    double zMax, eAbs, eStep;      /* the model's error constants, stated here */
    double jx, jy;                 /* sample offsets around X + 0.5 (nb == 0) */
    int nb, bandH;                 /* nb > 0: a STALE aaCtrl (ghsr.h M1) - row m is
                                      drawn by SLI chip ((m + 1) / bandH) % nb, at
                                      that chip's own offset */
    double bjx[4], bjy[4];
    double snap;                   /* the setup unit's largest vertex move */
    int snapMode;                  /* 0 exact 1 round 2 floor 3 ceil 4 random
                                      5 every coordinate + snap (the full allowance) */
    int fillRule;                  /* drawn triangles: 0 an edge sample is never drawn,
                                      1 top-left (watertight: ghsr.h M6) */
    unsigned clipLR, clipBT;
    long long zb[(SIM_MAXH + 2) * SIM_MAXW];
    /* depth / pixel state */
    int zfunc, zwrite, zenable, wbuf, cmpbias, alphabuf, floatsel, rectclip;
    int bias;                      /* zaColor depth bias, signed */
    int stencilOn, alphaTest, blend, chroma, chromaRange, stipple, alphaMask;
    int texChroma, chipMasked;     /* draw-time: ghsr.c passes recordOk = 0 */
    int pixelSample, taa, sli, allowSli, windowed, tbuf, clipCoords, zEnabled, auxBuf;
    int zoffBytes;
    int cull;                      /* GR_CULL_* */
    int lfbLock;
    unsigned primId;
} chip_t;

typedef struct {
    long long drops, triDrops, listDrops, violations, invBreaches, records, prims;
    long long stencilDrops, offStateDrops;
    int quiet;                     /* mutant runs: count, do not print */
} tally_t;

static chip_t C;
static ghsr_t Hs;
static tally_t T;

static long long *zat(chip_t *c, int X, int m) { return &c->zb[(m + 1) * c->W + X]; }

/* the model's error bound, stated independently of ghsr.h's struct */
static double model_err(const chip_t *c, double span, double grad, double ext)
{
    return c->eAbs + 2.0 * (ext + 2.0) * c->eStep + (grad * (ext + 2.0) + span) * (1.0 / 65536.0);
}

static void sim_mode(chip_t *c)
{
    c->zMax = c->is32 ? 16777215.0 : 65535.0;
    c->eStep = c->is32 ? 1.0 / 16.0 : 1.0 / 4096.0;
    c->eAbs = 3.0 + (c->zMax + 1.0) / 1048576.0;
}

/* the pixel rows/columns the chip can write (hardware clip) */
static void hwclip(const chip_t *c, int *x0, int *x1, int *y0, int *y1)
{
    int cy0 = (int)((c->clipBT >> 16) & 0xfff), cy1 = (int)(c->clipBT & 0xfff);
    *x0 = (int)((c->clipLR >> 16) & 0xfff);
    *x1 = (int)(c->clipLR & 0xfff);
    if (*x1 > c->W) *x1 = c->W;
    if (cy1 > c->H) cy1 = c->H;
    if (c->lowerLeft) {
        if (c->mirror) { int t = c->H - cy1; cy1 = c->H - cy0; cy0 = t; }
        cy0 += c->aoff;
        cy1 += c->aoff;
        if (cy0 < -1) cy0 = -1;
        if (cy1 > c->H + 1) cy1 = c->H + 1;
    } else {
        if (cy0 < 0) cy0 = 0;
    }
    *y0 = cy0;
    *y1 = cy1;
}

static int band_of(const chip_t *c, int m) { return ((m + 1) / c->bandH) % c->nb; }
static double sx_of(const chip_t *c, int X, int m)
{
    return X + 0.5 + (c->nb ? c->bjx[band_of(c, m)] : c->jx);
}
static double sy_of(const chip_t *c, int m)
{
    return m + 0.5 + (c->nb ? c->bjy[band_of(c, m)] : c->jy);
}

static void regs_of(const chip_t *c, ghsr_regs *r)
{
    unsigned fbz = 0;
    memset(r, 0, sizeof(*r));
    if (c->rectclip) fbz |= GHSR_FBZ_ENRECTCLIP;
    if (c->chroma) fbz |= GHSR_FBZ_ENCHROMAKEY;
    if (c->stipple) fbz |= GHSR_FBZ_ENSTIPPLE;
    if (c->wbuf) fbz |= GHSR_FBZ_WBUFFER;
    if (c->zenable) fbz |= GHSR_FBZ_ENDEPTHBUFFER;
    fbz |= (unsigned)c->zfunc << GHSR_FBZ_ZFUNC_SHIFT;
    if (c->zwrite) fbz |= GHSR_FBZ_ZAWRMASK;
    if (c->alphaMask) fbz |= GHSR_FBZ_ENALPHAMASK;
    if (c->zenable && !c->cmpbias) fbz |= GHSR_FBZ_ENZBIAS;
    if (c->lowerLeft) fbz |= GHSR_FBZ_YORIGIN;
    if (c->alphabuf) fbz |= GHSR_FBZ_ENALPHABUFFER;
    if (c->cmpbias) fbz |= GHSR_FBZ_ZCMP_ZACOLOR;
    if (c->floatsel) fbz |= GHSR_FBZ_DEPTH_FLOAT_SEL;
    r->fbzMode = fbz;
    r->alphaMode = (c->alphaTest ? (GHSR_AM_ENALPHAFUNC | (4u << GHSR_AM_ALPHAFUNC_SHIFT)) : 0) |
                   (c->blend ? GHSR_AM_ENALPHABLEND : 0);
    r->stencilMode = c->stencilOn == 1 ? GHSR_SM_ENABLE : c->stencilOn == 2 ? GHSR_SM_WMASK : 0;
    r->chromaRange = c->chromaRange ? GHSR_CR_ENCHROMARANGE : 0;
    r->zaColor = (unsigned)c->bias & GHSR_ZA_DEPTH;
    r->renderMode = (c->is32 ? GHSR_RM_32BPP : 0) |
                    (c->lowerLeft ? ((unsigned)(c->H - 1) << 3) & GHSR_RM_YORIGIN_TOP : 0);
    r->clipLeftRight = c->clipLR;
    r->clipBottomTop = c->clipBT;
    r->auxBufferAddr = 0x400000;
    r->auxBufferStride = 0x1000;
    r->zOffset = c->zoffBytes;
    r->zEnabled = c->zEnabled;
    r->xyOffset = 0;
    r->pixelSample = c->pixelSample;
    r->sliCount = c->sli;
    r->taa = c->taa;
    r->windowed = c->windowed;
    r->textureBuffer = c->tbuf;
    r->windowCoords = !c->clipCoords;
    r->auxBuffer = c->auxBuf;
}

/* what _grValidateState's hook does */
static void validate(void)
{
    ghsr_regs r;
    regs_of(&C, &r);
    ghsr_classify(&Hs, &r);
}

/* states in which ANY drop is wrong by definition (the class must be off) */
static int off_state(const chip_t *c)
{
    return c->pixelSample > 1 || c->taa || (c->sli > 1 && !c->allowSli) || c->windowed ||
           c->tbuf || c->clipCoords || !c->zEnabled || !c->auxBuf || !c->rectclip ||
           c->wbuf || c->floatsel || c->cmpbias || !c->zenable ||
           (c->zfunc != 1 && c->zfunc != 3) || c->bias != 0 || c->lfbLock ||
           (c->zwrite && c->alphabuf);
}

/* ---- geometry helpers for the model ---------------------------------------- */
typedef struct { double x[3], y[3], z[3]; } tri_t;

/* the setup unit's snap: deterministic - the same float always lands on the
 * same point (shared vertices of two triangles stay shared) */
static double snapv(const chip_t *c, double v)
{
    const double q = 1.0 / 16.0;
    switch (c->snapMode) {
    case 0: return v;
    case 1: return floor(v / q + 0.5) * q;
    case 2: return floor(v / q) * q;
    case 3: return ceil(v / q) * q;
    case 5: return v + c->snap;
    default: {
        union { double d; unsigned long long u; } b;
        unsigned long long h;
        b.d = v;
        h = b.u * 0x9e3779b97f4a7c15ull;
        h ^= h >> 29; h *= 0xbf58476d1ce4e5b9ull; h ^= h >> 32;
        return v + c->snap * (2.0 * (double)(h >> 11) / 9007199254740992.0 - 1.0);
    }
    }
}

/* edge function of p against a->b, sign normalized so the interior is >= 0.
 * Evaluated from the lexicographically smaller endpoint, so the two triangles
 * of a shared edge get bit-identical values of opposite sign (the chip's
 * fixed-point edge equations are exact - a model must not open cracks the
 * chip does not have). */
static double edgef(double ax, double ay, double bx, double by, double px, double py, double s)
{
    if (ax < bx || (ax == bx && ay <= by))
        return ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) * s;
    return -((ax - bx) * (py - by) - (ay - by) * (px - bx)) * s;
}

/* the culler's own view of a triangle's error (span, gradient, extent from
 * the unsnapped float vertices) - the model's bound for that triangle */
static double tri_err(const chip_t *c, const tri_t *t)
{
    double ux = t->x[1] - t->x[0], uy = t->y[1] - t->y[0], uz = t->z[1] - t->z[0];
    double vx = t->x[2] - t->x[0], vy = t->y[2] - t->y[0], vz = t->z[2] - t->z[0];
    double s2 = ux * vy - vx * uy, gx, gy, zmin, zmax, xmin, xmax, ymin, ymax, ext;
    int i;
    if (fabs(s2) < 1e-12) return 1e30;
    gx = (uz * vy - vz * uy) / s2;
    gy = (ux * vz - vx * uz) / s2;
    zmin = zmax = t->z[0]; xmin = xmax = t->x[0]; ymin = ymax = t->y[0];
    for (i = 1; i < 3; i++) {
        if (t->z[i] < zmin) zmin = t->z[i];
        if (t->z[i] > zmax) zmax = t->z[i];
        if (t->x[i] < xmin) xmin = t->x[i];
        if (t->x[i] > xmax) xmax = t->x[i];
        if (t->y[i] < ymin) ymin = t->y[i];
        if (t->y[i] > ymax) ymax = t->y[i];
    }
    ext = xmax - xmin;
    if (ymax - ymin > ext) ext = ymax - ymin;
    return model_err(c, zmax - zmin, fabs(gx) + fabs(gy), ext);
}

static int zpass(int func, long long f, long long s)
{
    switch (func & 7) {
    case 0: return 0;
    case 1: return f < s;
    case 2: return f == s;
    case 3: return f <= s;
    case 4: return f > s;
    case 5: return f != s;
    case 6: return f >= s;
    default: return 1;
    }
}

static int any_kill(const chip_t *c)
{
    return c->alphaTest || c->chroma || c->chromaRange || c->stipple || c->alphaMask ||
           c->stencilOn || c->texChroma || c->chipMasked;
}

static unsigned hashpx(unsigned a, unsigned b, unsigned d)
{
    unsigned h = a * 0x9e3779b1u ^ b * 0x85ebca77u ^ d * 0xc2b2ae3du;
    h ^= h >> 15; h *= 0x2c1b3c6du; h ^= h >> 12;
    return h;
}

/* draw one triangle on the model chip: snapped geometry, exclusive edges, the
 * highest fragment the model allows */
static void chip_draw(chip_t *c, const tri_t *t)
{
    double xs[3], ys[3], s2, s, e, gx, gy, xmin, xmax, ymin, ymax;
    int i, X, m, x0, x1, y0, y1;

    for (i = 0; i < 3; i++) {
        xs[i] = snapv(c, t->x[i]);
        ys[i] = snapv(c, t->y[i]);
    }
    s2 = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0]);
    if (s2 == 0.0) return;
    s = s2 > 0 ? 1.0 : -1.0;
    gx = ((t->z[1] - t->z[0]) * (ys[2] - ys[0]) - (t->z[2] - t->z[0]) * (ys[1] - ys[0])) / s2;
    gy = ((xs[1] - xs[0]) * (t->z[2] - t->z[0]) - (xs[2] - xs[0]) * (t->z[1] - t->z[0])) / s2;
    e = tri_err(c, t);
    if (e > 1e20) e = 0;           /* degenerate before the snap: no bound to push */
    xmin = xmax = xs[0]; ymin = ymax = ys[0];
    for (i = 1; i < 3; i++) {
        if (xs[i] < xmin) xmin = xs[i];
        if (xs[i] > xmax) xmax = xs[i];
        if (ys[i] < ymin) ymin = ys[i];
        if (ys[i] > ymax) ymax = ys[i];
    }
    hwclip(c, &x0, &x1, &y0, &y1);
    if (!c->rectclip) { x0 = 0; x1 = c->W; y0 = c->lowerLeft ? -1 : 0; y1 = c->lowerLeft ? c->H + 1 : c->H; }
    for (m = y0; m < y1; m++) {
        double py = sy_of(c, m);
        if (py < ymin - 1 || py > ymax + 1) continue;
        for (X = x0; X < x1; X++) {
            double px = sx_of(c, X, m), p;
            long long f, *zp;
            if (px < xmin - 1 || px > xmax + 1) continue;
            {
                int k, in = 1;
                for (k = 0; k < 3 && in; k++) {
                    const int n1 = (k + 1) % 3;
                    const double ev = edgef(xs[k], ys[k], xs[n1], ys[n1], px, py, s);
                    const double a = -(ys[n1] - ys[k]) * s, b = (xs[n1] - xs[k]) * s;
                    if (ev > 0) continue;
                    if (ev == 0 && c->fillRule == 1 && (a > 0 || (a == 0 && b > 0))) continue;
                    in = 0;
                }
                if (!in) continue;
            }
            if (any_kill(c) && (hashpx((unsigned)X, (unsigned)(m + 1), c->primId) & 1))
                continue;              /* the pixel is killed before the depth unit */
            p = t->z[0] + gx * (px - xs[0]) + gy * (py - ys[0]);
            if (c->wbuf || c->floatsel)
                f = (long long)(c->zMax - p);          /* another encoding */
            else
                f = (long long)floor(p + e) + c->bias;
            if (f < 0) f = 0;
            if (f > (long long)c->zMax) f = (long long)c->zMax;
            zp = zat(c, X, m);
            if (c->zenable) {
                if (!zpass(c->zfunc, f, c->cmpbias ? (long long)c->bias : *zp))
                    continue;
            }
            if (c->zwrite) {
                if (c->alphabuf)
                    *zp = (long long)(hashpx((unsigned)X, (unsigned)m, c->primId) % (unsigned)(c->zMax + 1));
                else
                    *zp = f;
            }
        }
    }
}

/* could triangle t (dropped) have written any pixel? every sample within a
 * snap of it, the lowest fragment the model allows, edges included */
static int could_write(chip_t *c, const tri_t *t)
{
    double s2, s, e, zmin, eta, len[3], xmin, xmax, ymin, ymax;
    int i, X, m, x0, x1, y0, y1;
    long long lowf;

    s2 = (t->x[1] - t->x[0]) * (t->y[2] - t->y[0]) - (t->x[2] - t->x[0]) * (t->y[1] - t->y[0]);
    if (s2 == 0.0) s2 = 1e-300;
    s = s2 > 0 ? 1.0 : -1.0;
    e = tri_err(c, t);
    zmin = t->z[0];
    xmin = xmax = t->x[0]; ymin = ymax = t->y[0];
    for (i = 1; i < 3; i++) {
        if (t->z[i] < zmin) zmin = t->z[i];
        if (t->x[i] < xmin) xmin = t->x[i];
        if (t->x[i] > xmax) xmax = t->x[i];
        if (t->y[i] < ymin) ymin = t->y[i];
        if (t->y[i] > ymax) ymax = t->y[i];
    }
    if (e > 1e20) return 1;                 /* unbounded: any drop is a violation */
    lowf = (long long)ceil(zmin - e) + c->bias;
    eta = c->snap * 1.4142135623730951;
    for (i = 0; i < 3; i++) {
        int j = (i + 1) % 3;
        len[i] = hypot(t->x[j] - t->x[i], t->y[j] - t->y[i]);
    }
    hwclip(c, &x0, &x1, &y0, &y1);
    if (!c->rectclip) { x0 = 0; x1 = c->W; y0 = c->lowerLeft ? -1 : 0; y1 = c->lowerLeft ? c->H + 1 : c->H; }
    for (m = y0; m < y1; m++) {
        double py = sy_of(c, m);
        if (py < ymin - c->snap - 1e-9 || py > ymax + c->snap + 1e-9) continue;
        for (X = x0; X < x1; X++) {
            double px = sx_of(c, X, m);
            long long st;
            if (px < xmin - c->snap - 1e-9 || px > xmax + c->snap + 1e-9) continue;
            if (edgef(t->x[0], t->y[0], t->x[1], t->y[1], px, py, s) < -eta * len[0] - 1e-9 ||
                edgef(t->x[1], t->y[1], t->x[2], t->y[2], px, py, s) < -eta * len[1] - 1e-9 ||
                edgef(t->x[2], t->y[2], t->x[0], t->y[0], px, py, s) < -eta * len[2] - 1e-9)
                continue;
            st = *zat(c, X, m);
            if (!c->zenable) return 1;
            if (c->wbuf || c->floatsel || c->cmpbias) return 1;
            if (zpass(3, lowf, st))          /* LEQUAL: the most permissive LESS-family test */
                return 1;
        }
    }
    return 0;
}

/* the grid's invariant: at every writable sample of a bounded tile, the
 * stored depth is at most the tile's bound */
static int check_invariant(const char *where)
{
    int X, m, x0, x1, y0, y1, bad = 0;
    hwclip(&C, &x0, &x1, &y0, &y1);
    if (!C.rectclip) { x0 = 0; x1 = C.W; y0 = C.lowerLeft ? -1 : 0; y1 = C.lowerLeft ? C.H + 1 : C.H; }
    if (Hs.dx0 > Hs.dx1) return 0;
    for (m = y0; m < y1; m++) {
        int ty;
        if (m < 0) continue;
        ty = m >> GHSR_TILE_SHIFT;
        if (ty < Hs.dy0 || ty > Hs.dy1) continue;
        for (X = x0; X < x1; X++) {
            int tx = X >> GHSR_TILE_SHIFT, b;
            if (tx < Hs.dx0 || tx > Hs.dx1) continue;
            b = Hs.bound[ty * GHSR_MAXT + tx];
            if (b == GHSR_EMPTY) continue;
            if (*zat(&C, X, m) > (long long)b) {
                if (!T.quiet && T.invBreaches < 5)
                    fprintf(stderr, "    invariant breach (%s): pixel %d,%d stored %lld > tile %d,%d bound %d\n",
                            where, X, m, *zat(&C, X, m), tx, ty, b);
                bad = 1;
                T.invBreaches++;
                return bad;
            }
        }
    }
    return bad;
}

/* ---- the harness: what ghsr.c does around a draw -------------------------- */
static float VB[64 * VF];

static void put_vtx(float *v, double x, double y, double z)
{
    v[0] = (float)x;
    v[1] = (float)y;
    v[2] = -12345.0f;              /* whatever sits between */
    v[3] = -12345.0f;
    v[C.zoffBytes >> 2] = (float)z;
}

static void tri_from(tri_t *t, const float *a, const float *b, const float *c)
{
    const float *v[3];
    int i;
    v[0] = a; v[1] = b; v[2] = c;
    for (i = 0; i < 3; i++) {
        t->x[i] = v[i][0];
        t->y[i] = v[i][1];
        t->z[i] = v[i][C.zoffBytes >> 2];
    }
}

/* Glide's independent-triangle cull (_grTriCull, in float as it computes) */
static int glide_culls(const float *a, const float *b, const float *c)
{
    float dxAB = a[0] - b[0], dxBC = b[0] - c[0], dyAB = a[1] - b[1], dyBC = b[1] - c[1];
    float area = dxAB * dyBC - dxBC * dyAB;
    union { float f; unsigned i; } j;
    j.f = area;
    if ((j.i & 0x7fffffffu) == 0) return 1;
    if (C.cull == GHSR_CULL_DISABLE) return 0;
    return (int)((j.i ^ ((unsigned)C.cull << 31)) & 0x80000000u) == 0;
}

static int finite3(const tri_t *t)
{
    int i;
    for (i = 0; i < 3; i++)
        if (!isfinite(t->x[i]) || !isfinite(t->y[i]) || !isfinite(t->z[i])) return 0;
    return 1;
}

static void submit_tri(const float *a, const float *b, const float *c)
{
    int dropped, recOk = !(C.texChroma || C.chipMasked);
    tri_t t;
    long long before = (long long)Hs.n.triRecorded;

    C.primId++;
    T.prims++;
    dropped = ghsr_tri(&Hs, a, b, c, C.cull, recOk);
    tri_from(&t, a, b, c);
    if (dropped) {
        T.drops++;
        T.triDrops++;
        if (C.stencilOn) T.stencilDrops++;
        if (off_state(&C)) {
            T.offStateDrops++;
            if (!T.quiet) fprintf(stderr, "    dropped in a state the class must refuse\n");
        }
        if (!finite3(&t) || could_write(&C, &t)) {
            T.violations++;
            if (!T.quiet && T.violations < 5)
                fprintf(stderr, "    VIOLATION: a dropped triangle could write (%g,%g,%g)(%g,%g,%g)(%g,%g,%g)\n",
                        t.x[0], t.y[0], t.z[0], t.x[1], t.y[1], t.z[1], t.x[2], t.y[2], t.z[2]);
        }
        return;
    }
    if ((long long)Hs.n.triRecorded != before) T.records++;
    if (!finite3(&t)) return;
    if (!glide_culls(a, b, c))
        chip_draw(&C, &t);
    check_invariant("triangle");
}

static void submit_list(int fan, int count, const float *base)
{
    int dropped, recOk = !(C.texChroma || C.chipMasked), i, k, idx[3], n;
    const float *ptrs[64];
    tri_t t;

    C.primId++;
    T.prims++;
    for (i = 0; i < count; i++) ptrs[i] = base + i * VF;
    if (irand(2))
        dropped = ghsr_list(&Hs, fan, 0, count, base, 0, VF, C.cull, recOk);
    else
        dropped = ghsr_list(&Hs, fan, 0, count, (const void *)ptrs, 1, 0, C.cull, recOk);
    if (dropped) {
        T.drops++;
        T.listDrops++;
        if (C.stencilOn) T.stencilDrops++;
        if (off_state(&C)) T.offStateDrops++;
        for (k = 0; k + 2 < count; k++) {
            tri_from(&t, fan ? ptrs[0] : ptrs[k], ptrs[k + 1], ptrs[k + 2]);
            if (!finite3(&t) || could_write(&C, &t)) {
                T.violations++;
                if (!T.quiet && T.violations < 5)
                    fprintf(stderr, "    VIOLATION: a dropped %s's triangle %d could write\n",
                            fan ? "fan" : "strip", k);
                break;
            }
        }
        /* the tail ghsr.c sends: 2 vertices draw nothing, 3 draw the last
         * (hidden) triangle - drawn here on the model like the chip would */
        n = ghsr_tail(fan, count, idx);
        if (n == 3) {
            tri_from(&t, ptrs[idx[0]], ptrs[idx[1]], ptrs[idx[2]]);
            if (finite3(&t) && C.cull == GHSR_CULL_DISABLE) chip_draw(&C, &t);
            check_invariant("tail");
        }
        return;
    }
    for (k = 0; k + 2 < count; k++) {
        tri_from(&t, fan ? ptrs[0] : ptrs[k], ptrs[k + 1], ptrs[k + 2]);
        if (!finite3(&t)) continue;
        /* the chip culls strips/fans itself, by a rule ghsr.h does not model:
         * with culling on, each sub-triangle is drawn or not at random */
        if (C.cull != GHSR_CULL_DISABLE && irand(2)) continue;
        chip_draw(&C, &t);
    }
    check_invariant("list");
}

/* ---- scene generation ------------------------------------------------------ */
static double near_edge(double edge)
{
    switch (irand(6)) {
    case 0: return edge;
    case 1: return edge + frange(-2e-5, 2e-5);           /* Mesa's clipped vertex */
    case 2: return edge + (edge == 0 ? -1.0 : 1.0) * frange(0, 40);   /* guard band */
    default: return edge + (edge == 0 ? 1.0 : -1.0) * frange(0, 20);
    }
}

static double zpick(double lo, double hi)
{
    return C.zMax * frange(lo, hi);
}

static void gen_tri(int kind);

/* one big triangle reaching into the guard band: it alone bounds many tiles */
static void gen_huge_tri(void)
{
    double zb = zpick(0.02, 0.45), dz = C.zMax * frange(0, 0.04);
    double cx = frange(0, C.W), cy = frange(0, C.H);
    float *v = VB;
    int i;
    for (i = 0; i < 3; i++) {
        double a = 6.2831853 * (i + frand() * 0.3) / 3.0;
        put_vtx(v + i * VF, cx + 150 * cos(a), cy + 150 * sin(a), zb + frange(0, dz));
        if (v[i * VF] < -60) v[i * VF] = -60;
        if (v[i * VF] > C.W + 60) v[i * VF] = (float)(C.W + 60);
        if (v[i * VF + 1] < -60) v[i * VF + 1] = -60;
        if (v[i * VF + 1] > C.H + 60) v[i * VF + 1] = (float)(C.H + 60);
    }
    submit_tri(v, v + VF, v + 2 * VF);
}

/* a small primitive aimed at a tile the grid bounds right now */
static void gen_into_bounded(void)
{
    int tries, t = -1;
    for (tries = 0; tries < 8 && t < 0; tries++) {
        int tx = irand(Hs.tilesX > 0 ? Hs.tilesX : 1), ty = irand(Hs.tilesY > 0 ? Hs.tilesY : 1);
        if (Hs.bound[ty * GHSR_MAXT + tx] != GHSR_EMPTY) t = ty * GHSR_MAXT + tx;
    }
    if (t < 0) { gen_tri(1); return; }
    {
        int tx = t % GHSR_MAXT, ty = t / GHSR_MAXT;
        double x0 = tx * 32.0 + frange(-2, 30), y0 = ty * 32.0 + frange(-2, 30), r = frange(0.5, 20);
        double b = (double)Hs.bound[t], z0;
        float *v = VB;
        int i;
        switch (irand(3)) {
        case 0: z0 = b + frange(-40, 40) * (C.is32 ? 256.0 : 1.0); break;   /* at the margin */
        case 1: z0 = b + C.zMax * frange(0, 0.3); break;                     /* behind */
        default: z0 = zpick(0, 1); break;
        }
        for (i = 0; i < 3; i++)
            put_vtx(v + i * VF, x0 + frange(-r, r), y0 + frange(-r, r),
                    z0 + frange(0, 30) * (C.is32 ? 256.0 : 1.0));
        if (irand(5) == 0) {
            put_vtx(v + 3 * VF, x0 + frange(-r, r), y0 + frange(-r, r), z0);
            submit_list(irand(2), 4, v);
        } else {
            submit_tri(v, v + VF, v + 2 * VF);
        }
    }
}

/* two triangles sharing an edge, often axis-aligned on a sample column/row
 * (where M6 decides who draws the edge's samples) */
static void gen_pair(void)
{
    double z0 = zpick(0.02, 0.5), dz = C.zMax * frange(0, 0.03);
    double mx = floor(frange(0, C.W)) + (irand(2) ? 0.5 : frange(0, 1));
    double my = floor(frange(0, C.H)) + (irand(2) ? 0.5 : frange(0, 1));
    double r = frange(20, 110);
    float *v = VB;
    if (irand(2)) {          /* vertical shared edge */
        put_vtx(v + 0 * VF, mx, my - r, z0 + frange(0, dz));
        put_vtx(v + 1 * VF, mx, my + r, z0 + frange(0, dz));
        put_vtx(v + 2 * VF, mx - frange(10, 120), my + frange(-r, r), z0 + frange(0, dz));
        put_vtx(v + 3 * VF, mx + frange(10, 120), my + frange(-r, r), z0 + frange(0, dz));
    } else if (irand(2)) {   /* horizontal */
        put_vtx(v + 0 * VF, mx - r, my, z0 + frange(0, dz));
        put_vtx(v + 1 * VF, mx + r, my, z0 + frange(0, dz));
        put_vtx(v + 2 * VF, mx + frange(-r, r), my - frange(10, 120), z0 + frange(0, dz));
        put_vtx(v + 3 * VF, mx + frange(-r, r), my + frange(10, 120), z0 + frange(0, dz));
    } else {                 /* any diagonal */
        put_vtx(v + 0 * VF, mx - frange(0, r), my - frange(0, r), z0 + frange(0, dz));
        put_vtx(v + 1 * VF, mx + frange(0, r), my + frange(0, r), z0 + frange(0, dz));
        put_vtx(v + 2 * VF, mx + frange(-r, r) - 60, my + frange(-r, r) + 60, z0 + frange(0, dz));
        put_vtx(v + 3 * VF, mx + frange(-r, r) + 60, my + frange(-r, r) - 60, z0 + frange(0, dz));
    }
    if (irand(2)) {
        submit_tri(v + 0 * VF, v + 1 * VF, v + 2 * VF);
        submit_tri(v + 1 * VF, v + 0 * VF, v + 3 * VF);
    } else {
        submit_tri(v + 0 * VF, v + 1 * VF, v + 2 * VF);
        submit_tri(v + 0 * VF, v + 3 * VF, v + 1 * VF);
    }
}

static void gen_big_occluder(void)
{
    /* a screen-ish rectangle as two triangles, near the eye */
    double x0 = near_edge(0), x1 = near_edge((double)C.W), y0 = near_edge(0), y1 = near_edge((double)C.H);
    double zb = zpick(0.02, 0.5), dz = C.zMax * frange(0, 0.05);
    float *v = VB;
    put_vtx(v + 0 * VF, x0, y0, zb + frange(0, dz));
    put_vtx(v + 1 * VF, x1, y0, zb + frange(0, dz));
    put_vtx(v + 2 * VF, x1, y1, zb + frange(0, dz));
    put_vtx(v + 3 * VF, x0, y1, zb + frange(0, dz));
    if (irand(3) == 0) {
        submit_list(1, 4, v);
    } else if (irand(2)) {
        submit_tri(v + 0 * VF, v + 1 * VF, v + 2 * VF);
        submit_tri(v + 0 * VF, v + 2 * VF, v + 3 * VF);
    } else {
        submit_tri(v + 0 * VF, v + 2 * VF, v + 1 * VF);   /* the other winding */
        submit_tri(v + 0 * VF, v + 3 * VF, v + 2 * VF);
    }
}

/* A triangle whose one edge runs along an interior tile boundary JUST past the
 * culler's own limit for the tiles beside it (their sample rectangle grown by
 * GHSR_JIT, plus GHSR_ETA and GHSR_EPS_XY) and whose apex sits in the guard
 * band beyond them, so it bounds that column (or row) of tiles only when every
 * sample the model allows is inside it: where a model past the jitter or the
 * snap allowance shows, and where the culler's margins are thinnest. */
static void gen_margin_occluder(void)
{
    const double lim = GHSR_JIT + GHSR_ETA + GHSR_EPS_XY + frange(1e-3, 0.5) * (irand(4) ? 1.0 : 0.05);
    const int vert = irand(2), len = vert ? C.W : C.H, other = vert ? C.H : C.W;
    const int n = len >> GHSR_TILE_SHIFT;
    const double k = (double)(GHSR_TILE * (1 + irand(n > 1 ? n - 1 : 1)));
    double zb = zpick(0.02, 0.45), dz = C.zMax * frange(0, 0.02), e, apex;
    float *v = VB;
    int i;

    if (irand(2)) { e = k - 0.5 + lim; apex = -60.0; }        /* the tiles before k */
    else { e = k + 0.5 - lim; apex = len + 60.0; }            /* the tiles from k on */
    for (i = 0; i < 3; i++) {
        const double along = i == 0 ? -60.0 : i == 1 ? other + 60.0 : other * 0.5;
        const double across = i < 2 ? e : apex;
        if (vert) put_vtx(v + i * VF, across, along, zb + frange(0, dz));
        else put_vtx(v + i * VF, along, across, zb + frange(0, dz));
    }
    if (irand(2)) submit_tri(v, v + VF, v + 2 * VF);
    else submit_tri(v + VF, v, v + 2 * VF);                    /* the other winding */
}

static void gen_tri(int kind)
{
    double cx = frange(-10, C.W + 10), cy = frange(-10, C.H + 10), r, z0, zs;
    float *v = VB;
    int i;
    switch (kind) {
    case 0: r = frange(0.1, 3); break;          /* tiny */
    case 1: r = frange(3, 30); break;
    case 2: r = frange(30, 200); break;         /* large */
    default: r = frange(0.5, 80); break;
    }
    z0 = zpick(0.0, 1.0);
    zs = (irand(4) == 0) ? C.zMax * frange(0, 0.9) : C.zMax * frange(0, 0.02);
    for (i = 0; i < 3; i++) {
        double x = cx + frange(-r, r), y = cy + frange(-r, r), z = z0 + frange(-zs, zs);
        if (irand(8) == 0) x = near_edge(irand(2) ? 0.0 : (double)C.W);
        if (irand(8) == 0) y = near_edge(irand(2) ? 0.0 : (double)C.H);
        if (z < 0 && irand(4)) z = -z;
        put_vtx(v + i * VF, x, y, z);
    }
    if (irand(10) == 0) {                       /* a sliver: two vertices almost coincide */
        v[2 * VF + 0] = v[1 * VF + 0] + (float)frange(-0.01, 0.01);
        v[2 * VF + 1] = v[1 * VF + 1] + (float)frange(-0.01, 0.01);
    }
    if (irand(200) == 0) v[irand(3) * VF + irand(2)] = (float)(irand(2) ? NAN : INFINITY);
    if (irand(100) == 0) v[irand(3) * VF] = (float)frange(-3000, 3000);
    submit_tri(v, v + VF, v + 2 * VF);
}

/* something just behind the occluder - where the error margins decide */
static void gen_close_behind(void)
{
    double cx = frange(0, C.W), cy = frange(0, C.H), r = frange(2, 60), z0;
    float *v = VB;
    int i;
    z0 = zpick(0.0, 0.55) + frange(-200, 200) * (C.is32 ? 256.0 : 1.0);
    for (i = 0; i < 3; i++)
        put_vtx(v + i * VF, cx + frange(-r, r), cy + frange(-r, r),
                z0 + frange(0, 50) * (C.is32 ? 256.0 : 1.0));
    submit_tri(v, v + VF, v + 2 * VF);
}

static void gen_list(void)
{
    int n = 3 + irand(6), i, fan = irand(2);
    double cx = frange(0, C.W), cy = frange(0, C.H), r = frange(2, 120), z0 = zpick(0.05, 1.0);
    float *v = VB;
    for (i = 0; i < n; i++) {
        double a = 6.2831853 * i / n;
        double x = fan ? cx + r * cos(a) * frange(0.5, 1) : cx + frange(-r, r);
        double y = fan ? cy + r * sin(a) * frange(0.5, 1) : cy + frange(-r, r);
        put_vtx(v + i * VF, x, y, z0 + C.zMax * frange(0, 0.03));
    }
    submit_list(fan, n, v);
}

static void set_clip(int full)
{
    if (full || irand(3)) {
        C.clipLR = ((unsigned)0 << 16) | (unsigned)C.W;
        C.clipBT = ((unsigned)0 << 16) | (unsigned)C.H;
    } else {
        int x0 = irand(C.W / 2), x1 = x0 + 1 + irand(C.W - x0);
        int y0 = irand(C.H / 2), y1 = y0 + 1 + irand(C.H - y0);
        C.clipLR = ((unsigned)x0 << 16) | (unsigned)x1;
        C.clipBT = ((unsigned)y0 << 16) | (unsigned)y1;
    }
}

static void base_state(void)
{
    C.zfunc = irand(2) ? 1 : 3;
    C.zwrite = 1; C.zenable = 1; C.wbuf = 0; C.cmpbias = 0; C.alphabuf = 0; C.floatsel = 0;
    C.rectclip = 1; C.bias = 0; C.stencilOn = 0; C.alphaTest = 0; C.blend = 0; C.chroma = 0;
    C.chromaRange = 0; C.stipple = 0; C.alphaMask = 0; C.texChroma = 0; C.chipMasked = 0;
    C.pixelSample = 1; C.taa = 0; C.sli = 1; C.windowed = 0; C.tbuf = 0; C.clipCoords = 0;
    C.zEnabled = 1; C.auxBuf = 1;
    C.cull = irand(3);
}

static void state_change(void)
{
    switch (irand(24)) {
    case 0: case 1: case 2: C.zfunc = irand(8); break;
    case 3: case 4: C.zfunc = irand(2) ? 1 : 3; break;
    case 5: C.zwrite = !C.zwrite; break;
    case 6: C.alphaTest = !C.alphaTest; break;
    case 7: C.blend = !C.blend; break;
    case 8: C.chroma = !C.chroma; break;
    case 9: C.stipple = !C.stipple; break;
    case 10: C.stencilOn = irand(3); break;
    case 11: C.bias = irand(2) ? 0 : (irand(2) ? 1 : -3); break;
    case 12: C.texChroma = !C.texChroma; break;
    case 13: C.chipMasked = !C.chipMasked; break;
    case 14: C.cull = irand(3); break;
    case 15: C.wbuf = !C.wbuf; break;
    case 16: C.zenable = !C.zenable; break;
    case 17: C.cmpbias = irand(4) == 0; break;
    case 18: C.alphabuf = irand(4) == 0; break;
    case 19: C.pixelSample = irand(4) == 0 ? 2 : 1; break;
    case 20: C.sli = irand(3) == 0 ? 4 : 1; break;
    case 21: C.alphaMask = !C.alphaMask; break;
    case 22: C.chromaRange = !C.chromaRange; break;
    default: base_state(); break;
    }
    validate();
}

/* ---- a stale aaCtrl (ghsr.h M1) -----------------------------------------------
 * aaCtrl's primary X/Y fields (3.4 two's complement, 1/16 px) are added to
 * every vertex whether or not AA is on, a non-AA open never writes aaCtrl, and
 * a KILLED AA client leaves its jitter row on every chip - in SLI each chip
 * draws its own scan lines at its own offset. These are Glide's own values:
 * every jitter string of h3defs.h, the rows gpci.c builds from them for a
 * four-chip board (7/8/9 with FX_GLIDE_AA_SAMPLE set, 10/11/12 without: the
 * 2x/4x/8x sessions .124 really runs), and the aaCtrl words .124's Glide
 * wrote for 10/11/12 (traced). tests/python/test_h5_glide_hsr.py checks the
 * strings against h3defs.h, the rows against gpci.c and the words against
 * the traces in voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_vendor_0930. */
typedef struct { const char *name, *val; } aa_str_t;
static const aa_str_t AA_STR[] = {
    { "PRIBUFVTXOFFX_2SMPL_DEF", "-0.750" },
    { "PRIBUFVTXOFFX_4SMPL_CHP0_DEF", "-0.625" },
    { "PRIBUFVTXOFFX_4SMPL_CHP1_DEF", "-0.875" },
    { "PRIBUFVTXOFFX_8SMPL_CHP0_DEF", "-0.625" },
    { "PRIBUFVTXOFFX_8SMPL_CHP1_DEF", "-0.125" },
    { "PRIBUFVTXOFFX_8SMPL_CHP2_DEF", "-0.875" },
    { "PRIBUFVTXOFFX_8SMPL_CHP3_DEF", "-0.375" },
    { "PRIBUFVTXOFFX_2SMPL_CORRECT_DEF", "-0.250" },
    { "PRIBUFVTXOFFX_4SMPL_CHP0_CORRECT_DEF", "-0.125" },
    { "PRIBUFVTXOFFX_4SMPL_CHP1_CORRECT_DEF", "-0.375" },
    { "PRIBUFVTXOFFX_8SMPL_CHP0_CORRECT_DEF", "-0.125" },
    { "PRIBUFVTXOFFX_8SMPL_CHP1_CORRECT_DEF", "-0.375" },
    { "PRIBUFVTXOFFX_8SMPL_CHP2_CORRECT_DEF", "0.375" },
    { "PRIBUFVTXOFFX_8SMPL_CHP3_CORRECT_DEF", "0.125" },
    { "PRIBUFVTXOFFY_2SMPL_DEF", "-0.750" },
    { "PRIBUFVTXOFFY_4SMPL_CHP0_DEF", "-0.875" },
    { "PRIBUFVTXOFFY_4SMPL_CHP1_DEF", "-0.375" },
    { "PRIBUFVTXOFFY_8SMPL_CHP0_DEF", "-0.875" },
    { "PRIBUFVTXOFFY_8SMPL_CHP1_DEF", "-0.625" },
    { "PRIBUFVTXOFFY_8SMPL_CHP2_DEF", "-0.375" },
    { "PRIBUFVTXOFFY_8SMPL_CHP3_DEF", "-0.125" },
    { "PRIBUFVTXOFFY_2SMPL_CORRECT_DEF", "-0.250" },
    { "PRIBUFVTXOFFY_4SMPL_CHP0_CORRECT_DEF", "-0.375" },
    { "PRIBUFVTXOFFY_4SMPL_CHP1_CORRECT_DEF", "0.125" },
    { "PRIBUFVTXOFFY_8SMPL_CHP0_CORRECT_DEF", "-0.375" },
    { "PRIBUFVTXOFFY_8SMPL_CHP1_CORRECT_DEF", "0.125" },
    { "PRIBUFVTXOFFY_8SMPL_CHP2_CORRECT_DEF", "-0.125" },
    { "PRIBUFVTXOFFY_8SMPL_CHP3_CORRECT_DEF", "0.375" },
    { "SECBUFVTXOFFX_2SMPL_DEF", "-0.250" },
    { "SECBUFVTXOFFX_4SMPL_CHP0_DEF", "-0.125" },
    { "SECBUFVTXOFFX_4SMPL_CHP1_DEF", "-0.375" },
    { "SECBUFVTXOFFX_8SMPL_CHP0_DEF", "-0.75" },
    { "SECBUFVTXOFFX_8SMPL_CHP1_DEF", "-0.375" },
    { "SECBUFVTXOFFX_8SMPL_CHP2_DEF", "-0.25" },
    { "SECBUFVTXOFFX_8SMPL_CHP3_DEF", "-0.625" },
    { "SECBUFVTXOFFX_2SMPL_CORRECT_DEF", "0.250" },
    { "SECBUFVTXOFFX_4SMPL_CHP0_CORRECT_DEF", "0.375" },
    { "SECBUFVTXOFFX_4SMPL_CHP1_CORRECT_DEF", "0.125" },
    { "SECBUFVTXOFFX_8SMPL_CHP0_CORRECT_DEF", "-0.25" },
    { "SECBUFVTXOFFX_8SMPL_CHP1_CORRECT_DEF", "-0.125" },
    { "SECBUFVTXOFFX_8SMPL_CHP2_CORRECT_DEF", "0.125" },
    { "SECBUFVTXOFFX_8SMPL_CHP3_CORRECT_DEF", "0.25" },
    { "SECBUFVTXOFFY_2SMPL_DEF", "-0.250" },
    { "SECBUFVTXOFFY_4SMPL_CHP0_DEF", "-0.625" },
    { "SECBUFVTXOFFY_4SMPL_CHP1_DEF", "-0.125" },
    { "SECBUFVTXOFFY_8SMPL_CHP0_DEF", "-0.625" },
    { "SECBUFVTXOFFY_8SMPL_CHP1_DEF", "-0.75" },
    { "SECBUFVTXOFFY_8SMPL_CHP2_DEF", "-0.375" },
    { "SECBUFVTXOFFY_8SMPL_CHP3_DEF", "-0.25" },
    { "SECBUFVTXOFFY_2SMPL_CORRECT_DEF", "0.250" },
    { "SECBUFVTXOFFY_4SMPL_CHP0_CORRECT_DEF", "-0.125" },
    { "SECBUFVTXOFFY_4SMPL_CHP1_CORRECT_DEF", "0.375" },
    { "SECBUFVTXOFFY_8SMPL_CHP0_CORRECT_DEF", "-0.125" },
    { "SECBUFVTXOFFY_8SMPL_CHP1_CORRECT_DEF", "0.25" },
    { "SECBUFVTXOFFY_8SMPL_CHP2_CORRECT_DEF", "-0.25" },
    { "SECBUFVTXOFFY_8SMPL_CHP3_CORRECT_DEF", "0.125" },
};
#define AA_NSTR ((int)(sizeof(AA_STR) / sizeof(AA_STR[0])))

/* gpci.c's aaXOffset/aaYOffset rows for four chips; twoPerChip = the shape
 * keeps two samples a chip, so _grAAOffsetValue sets AA_ENABLE (bit 28) */
typedef struct { int row, twoPerChip; const char *x[8], *y[8]; } aa_row_t;
#define AA_P(s) "PRIBUFVTXOFF" s
#define AA_S(s) "SECBUFVTXOFF" s
static const aa_row_t AA_ROWS[] = {
    { 7, 0, { AA_P("X_2SMPL_DEF"), AA_S("X_2SMPL_DEF"), AA_S("X_2SMPL_DEF"), AA_P("X_2SMPL_DEF"),
              AA_P("X_2SMPL_DEF"), AA_S("X_2SMPL_DEF"), AA_S("X_2SMPL_DEF"), AA_P("X_2SMPL_DEF") },
            { AA_P("Y_2SMPL_DEF"), AA_S("Y_2SMPL_DEF"), AA_S("Y_2SMPL_DEF"), AA_P("Y_2SMPL_DEF"),
              AA_P("Y_2SMPL_DEF"), AA_S("Y_2SMPL_DEF"), AA_S("Y_2SMPL_DEF"), AA_P("Y_2SMPL_DEF") } },
    { 8, 0, { AA_P("X_4SMPL_CHP0_DEF"), AA_P("X_4SMPL_CHP1_DEF"), AA_S("X_4SMPL_CHP0_DEF"),
              AA_S("X_4SMPL_CHP1_DEF"), AA_P("X_4SMPL_CHP1_DEF"), AA_P("X_4SMPL_CHP0_DEF"),
              AA_S("X_4SMPL_CHP1_DEF"), AA_S("X_4SMPL_CHP0_DEF") },
            { AA_P("Y_4SMPL_CHP0_DEF"), AA_P("Y_4SMPL_CHP1_DEF"), AA_S("Y_4SMPL_CHP0_DEF"),
              AA_S("Y_4SMPL_CHP1_DEF"), AA_P("Y_4SMPL_CHP1_DEF"), AA_P("Y_4SMPL_CHP0_DEF"),
              AA_S("Y_4SMPL_CHP1_DEF"), AA_S("Y_4SMPL_CHP0_DEF") } },
    { 9, 1, { AA_P("X_8SMPL_CHP0_DEF"), AA_S("X_8SMPL_CHP0_DEF"), AA_P("X_8SMPL_CHP1_DEF"),
              AA_S("X_8SMPL_CHP1_DEF"), AA_P("X_8SMPL_CHP2_DEF"), AA_S("X_8SMPL_CHP2_DEF"),
              AA_P("X_8SMPL_CHP3_DEF"), AA_S("X_8SMPL_CHP3_DEF") },
            { AA_P("Y_8SMPL_CHP0_DEF"), AA_S("Y_8SMPL_CHP0_DEF"), AA_P("Y_8SMPL_CHP1_DEF"),
              AA_S("Y_8SMPL_CHP1_DEF"), AA_P("Y_8SMPL_CHP2_DEF"), AA_S("Y_8SMPL_CHP2_DEF"),
              AA_P("Y_8SMPL_CHP3_DEF"), AA_S("Y_8SMPL_CHP3_DEF") } },
    { 10, 0, { AA_P("X_2SMPL_CORRECT_DEF"), AA_S("X_2SMPL_CORRECT_DEF"), AA_S("X_2SMPL_CORRECT_DEF"),
               AA_P("X_2SMPL_CORRECT_DEF"), AA_P("X_2SMPL_CORRECT_DEF"), AA_S("X_2SMPL_CORRECT_DEF"),
               AA_S("X_2SMPL_CORRECT_DEF"), AA_P("X_2SMPL_CORRECT_DEF") },
             { AA_P("Y_2SMPL_CORRECT_DEF"), AA_S("Y_2SMPL_CORRECT_DEF"), AA_S("Y_2SMPL_CORRECT_DEF"),
               AA_P("Y_2SMPL_CORRECT_DEF"), AA_P("Y_2SMPL_CORRECT_DEF"), AA_S("Y_2SMPL_CORRECT_DEF"),
               AA_S("Y_2SMPL_CORRECT_DEF"), AA_P("Y_2SMPL_CORRECT_DEF") } },
    { 11, 0, { AA_P("X_4SMPL_CHP0_CORRECT_DEF"), AA_P("X_4SMPL_CHP1_CORRECT_DEF"),
               AA_S("X_4SMPL_CHP1_CORRECT_DEF"), AA_S("X_4SMPL_CHP0_CORRECT_DEF"),
               AA_P("X_4SMPL_CHP1_CORRECT_DEF"), AA_P("X_4SMPL_CHP0_CORRECT_DEF"),
               AA_S("X_4SMPL_CHP0_CORRECT_DEF"), AA_S("X_4SMPL_CHP1_CORRECT_DEF") },
             { AA_P("Y_4SMPL_CHP0_CORRECT_DEF"), AA_P("Y_4SMPL_CHP1_CORRECT_DEF"),
               AA_S("Y_4SMPL_CHP1_CORRECT_DEF"), AA_S("Y_4SMPL_CHP0_CORRECT_DEF"),
               AA_P("Y_4SMPL_CHP1_CORRECT_DEF"), AA_P("Y_4SMPL_CHP0_CORRECT_DEF"),
               AA_S("Y_4SMPL_CHP0_CORRECT_DEF"), AA_S("Y_4SMPL_CHP1_CORRECT_DEF") } },
    { 12, 1, { AA_P("X_8SMPL_CHP0_CORRECT_DEF"), AA_S("X_8SMPL_CHP0_CORRECT_DEF"),
               AA_P("X_8SMPL_CHP1_CORRECT_DEF"), AA_S("X_8SMPL_CHP1_CORRECT_DEF"),
               AA_P("X_8SMPL_CHP2_CORRECT_DEF"), AA_S("X_8SMPL_CHP2_CORRECT_DEF"),
               AA_P("X_8SMPL_CHP3_CORRECT_DEF"), AA_S("X_8SMPL_CHP3_CORRECT_DEF") },
             { AA_P("Y_8SMPL_CHP0_CORRECT_DEF"), AA_S("Y_8SMPL_CHP0_CORRECT_DEF"),
               AA_P("Y_8SMPL_CHP1_CORRECT_DEF"), AA_S("Y_8SMPL_CHP1_CORRECT_DEF"),
               AA_P("Y_8SMPL_CHP2_CORRECT_DEF"), AA_S("Y_8SMPL_CHP2_CORRECT_DEF"),
               AA_P("Y_8SMPL_CHP3_CORRECT_DEF"), AA_S("Y_8SMPL_CHP3_CORRECT_DEF") } },
};
#define AA_NROWS ((int)(sizeof(AA_ROWS) / sizeof(AA_ROWS[0])))

/* what .124's Glide wrote, chip 0..3 (FX_GLIDE_TRACE=2 "aaCtrl: fifo write
 * (reg=chip)"): q2aa3.trace.gz 2x, q2aa4x.trace.gz 4x, run8x_readen/
 * q2aa8x2.trace 8x - sampleOffsetIndex 10, 11, 12 */
static const struct { int row; unsigned w[4]; } AA_TRACED[] = {
    { 10, { 0x01830204u, 0x0081060cu, 0x01830204u, 0x0081060cu } },
    { 11, { 0x01408106u, 0x00c3870au, 0x00418502u, 0x01c2830eu } },
    { 12, { 0x10c10106u, 0x11818502u, 0x1082830eu, 0x1143070au } },
};

/* the largest vertex offset any of it can leave: 14/16 px (computed and
 * pinned by stale_aactrl_rows_match_the_traces_and_fit_the_tolerance) */
#define AA_STALE_MAX (14.0 / 16.0)

/* gpci.c GLIDE_34GETENV of a string: ((signed char)(atof(s) * 16.0f) + 8) & 0x7f */
static unsigned aa_field(const char *name)
{
    int i;
    for (i = 0; i < AA_NSTR; i++)
        if (!strcmp(AA_STR[i].name, name))
            return (unsigned)(((signed char)(atof(AA_STR[i].val) * 16.0f) + 8) & 0x7f);
    CHECK(0, "a jitter row names a string the table lacks");
    return 0;
}

/* a 7-bit 3.4 field as pixels */
static double aa_px(unsigned f)
{
    int v = (int)(f & 0x7f);
    return (v & 0x40 ? v - 0x80 : v) / 16.0;
}

/* _grAAOffsetValue's aaCtrl word for one chip of a row */
static unsigned aa_word(const aa_row_t *r, int chip)
{
    return aa_field(r->x[chip * 2]) | aa_field(r->y[chip * 2]) << 7 |
           aa_field(r->x[chip * 2 + 1]) << 14 | aa_field(r->y[chip * 2 + 1]) << 21 |
           (r->twoPerChip ? 1u << 28 : 0u);
}

/* The model chip with a stale aaCtrl: four SLI chips, each drawing its band of
 * scan lines at its own primary offset. The chip ADDS the offset to every
 * vertex, so the sample moves by minus it; the sign is also flipped at random
 * (the y offset is applied before or after the lower-left origin's mirror -
 * unproven - and a symmetric tolerance must hold either way).
 *   kind 0: one of Glide's rows 7-12 (a killed 2x/4x/8x client)
 *   kind 1: any 3.4 values up to AA_STALE_MAX (any board, any row)
 *   kind 2: any values up to `lim` (the checker's mutants) */
static void set_stale(chip_t *c, int kind, double lim)
{
    const aa_row_t *r = &AA_ROWS[irand(AA_NROWS)];
    double sx = irand(2) ? -1.0 : 1.0, sy = irand(2) ? -1.0 : 1.0;
    int k;

    c->nb = 4;
    c->bandH = 1 << irand(6);
    for (k = 0; k < 4; k++) {
        if (kind == 0) {
            c->bjx[k] = sx * aa_px(aa_field(r->x[k * 2]));
            c->bjy[k] = sy * aa_px(aa_field(r->y[k * 2]));
        } else if (kind == 1) {
            c->bjx[k] = (irand(29) - 14) / 16.0;
            c->bjy[k] = (irand(29) - 14) / 16.0;
        } else {
            c->bjx[k] = irand(3) ? frange(-lim, lim) : (irand(2) ? lim : -lim);
            c->bjy[k] = irand(3) ? frange(-lim, lim) : (irand(2) ? lim : -lim);
        }
    }
}

typedef struct { double jit, snap; int skipClearReset, mutateErr, fill, stale; } run_opts;

static void scene(const run_opts *o)
{
    static const int sizes[][2] = { {64, 64}, {96, 64}, {100, 75}, {128, 96}, {33, 47},
                                    {160, 120}, {96, 96}, {127, 33} };
    int s = irand(8), op, nops = 30 + irand(40), X, m;

    C.W = sizes[s][0];
    C.H = sizes[s][1];
    C.lowerLeft = irand(2);
    C.is32 = irand(2);
    C.mirror = C.lowerLeft && irand(4) == 0;
    C.aoff = C.lowerLeft ? irand(3) - 1 : 0;
    C.jx = irand(4) == 0 ? (irand(2) ? o->jit : -o->jit) : irand(3) == 0 ? 0.0 : frange(-o->jit, o->jit);
    C.jy = irand(4) == 0 ? (irand(2) ? o->jit : -o->jit) : irand(3) == 0 ? 0.0 : frange(-o->jit, o->jit);
    C.nb = 0;
    if (o->stale == 1)
        set_stale(&C, irand(3) ? 0 : 1, 0.0);       /* Glide's own rows, or any 3.4 value */
    else if (o->stale == 2)
        set_stale(&C, 2, o->jit);                   /* per chip, anything up to o->jit */
    C.fillRule = o->fill >= 0 ? o->fill : irand(2);
    C.snap = o->snap;
    C.snapMode = o->snap > GHSR_SNAP ? 4 : irand(5);   /* a mutant snap moves every vertex */
    C.zoffBytes = irand(2) ? 8 : 12;
    C.allowSli = irand(2);
    C.lfbLock = 0;
    sim_mode(&C);
    base_state();
    set_clip(irand(4) != 0);

    /* a new open */
    if (!ghsr_screen(&Hs, C.W, C.H)) { CHECK(0, "screen refused"); return; }
    Hs.allowSli = C.allowSli;
    validate();
    if (o->mutateErr) { Hs.eAbs = 0; Hs.eStep = 0; }

    /* the frame's clear */
    for (m = -1; m <= C.H; m++)
        for (X = 0; X < C.W; X++)
            *zat(&C, X, m) = (long long)C.zMax;
    if (!o->skipClearReset) ghsr_reset(&Hs, GHSR_WHY_CLEAR);

    for (op = 0; op < nops; op++) {
        int r = irand(100);
        if (r < 6) gen_big_occluder();
        else if (r < 10) gen_huge_tri();
        else if (r < 14) gen_pair();
        else if (r < 19) gen_margin_occluder();
        else if (r < 30) gen_tri(irand(4));
        else if (r < 42) gen_close_behind();
        else if (r < 60) gen_into_bounded();
        else if (r < 68) gen_list();
        else if (r < 86) { state_change(); if (o->mutateErr) { Hs.eAbs = 0; Hs.eStep = 0; } check_invariant("state"); }
        else if (r < 89) {                    /* a clear (to a random depth, often far) */
            long long v = irand(3) ? (long long)C.zMax : (long long)(C.zMax * frand());
            for (m = -1; m <= C.H; m++)
                for (X = 0; X < C.W; X++)
                    *zat(&C, X, m) = v;
            if (!o->skipClearReset) ghsr_reset(&Hs, GHSR_WHY_CLEAR);
            check_invariant("clear");
        } else if (r < 92) {                  /* an LFB write lock, maybe draws inside */
            int k, nw = 1 + irand(40);
            ghsr_reset(&Hs, GHSR_WHY_LFB);
            Hs.lfbLock = 1;
            C.lfbLock = 1;
            if (irand(2)) gen_tri(2);
            for (k = 0; k < nw; k++)
                *zat(&C, irand(C.W), irand(C.H)) = (long long)(C.zMax * frand());
            if (irand(2)) gen_close_behind();
            ghsr_reset(&Hs, GHSR_WHY_LFB);
            Hs.lfbLock = 0;
            C.lfbLock = 0;
            check_invariant("lfb");
        } else if (r < 94) {                  /* a swap */
            ghsr_reset(&Hs, GHSR_WHY_SWAP);
            if (irand(2)) for (m = -1; m <= C.H; m++)
                for (X = 0; X < C.W; X++)
                    *zat(&C, X, m) = (long long)C.zMax;
            if (!o->skipClearReset) ghsr_reset(&Hs, GHSR_WHY_CLEAR);
        } else if (r < 97) {                  /* a scissor change */
            set_clip(0);
            validate();
            check_invariant("clip");
        } else {                              /* origin flip */
            C.lowerLeft = !C.lowerLeft;
            C.aoff = C.lowerLeft ? irand(3) - 1 : 0;
            validate();
            check_invariant("origin");
        }
    }
}

/* a longer soak: cc -O2 -DHSR_SOAK=25 -DHSR_SEED=<n> ... (the suite runs 1) */
#ifndef HSR_SOAK
#define HSR_SOAK 1
#endif
#ifndef HSR_SEED
#define HSR_SEED 0
#endif

static void run_scenes(int n, const run_opts *o, int level, unsigned long long seed)
{
    int i, quiet = T.quiet;
    if (!quiet) n *= HSR_SOAK;
    rs = seed ^ (0x9e3779b97f4a7c15ull * (unsigned long long)HSR_SEED);
    if (!rs) rs = 1;
    memset(&T, 0, sizeof(T));
    T.quiet = quiet;
    ghsr_init(&Hs, level, 256, 0);
    for (i = 0; i < n; i++)
        scene(o);
}

/* ---- (a) + (b): random scenes --------------------------------------------------- */

TEST(random_scenes_never_drop_a_visible_primitive_level2)
{
    run_opts o = { GHSR_JIT, GHSR_SNAP, 0, 0, -1 };
    T.quiet = 0;
    run_scenes(1200, &o, 2, 0x51ed270b2a7c3f11ull);
    printf("        level 2: %lld primitives, %lld dropped (%lld triangles, %lld strips/fans), "
           "%lld occluder records\n", T.prims, T.drops, T.triDrops, T.listDrops, T.records);
    CHECK_EQ_I(T.violations, 0);
    CHECK_EQ_I(T.invBreaches, 0);
    CHECK_EQ_I(T.offStateDrops, 0);
    CHECK_EQ_I(T.stencilDrops, 0);
    CHECK(T.triDrops > 150, "the random scenes drop hidden triangles");
    CHECK(T.listDrops > 20, "the random scenes drop hidden strips/fans");
    CHECK(T.records > 400, "the random scenes record occluders");
}

TEST(random_scenes_never_drop_a_visible_primitive_level1)
{
    run_opts o = { GHSR_JIT, GHSR_SNAP, 0, 0, -1 };
    T.quiet = 0;
    run_scenes(600, &o, 1, 0x0badc0ffee123457ull);
    printf("        level 1 (min area 256): %lld primitives, %lld dropped\n", T.prims, T.drops);
    CHECK_EQ_I(T.violations, 0);
    CHECK_EQ_I(T.invBreaches, 0);
    CHECK_EQ_I(T.offStateDrops, 0);
    CHECK(T.drops > 20, "level 1 drops large hidden primitives");
}

TEST(random_scenes_never_drop_a_visible_primitive_level3_pairs)
{
    run_opts o = { GHSR_JIT, GHSR_SNAP, 0, 0, 1 };      /* a top-left (watertight) chip: M6 */
    long long drops2;
    T.quiet = 0;
    run_scenes(800, &o, 2, 0x5eed5eed5eed5eedull);
    drops2 = T.drops;
    CHECK_EQ_I(T.violations, 0);                       /* the level-2 run on a watertight chip */
    CHECK_EQ_I(T.invBreaches, 0);
    CHECK_EQ_I(T.offStateDrops, 0);
    run_scenes(800, &o, 3, 0x5eed5eed5eed5eedull);
    printf("        level 3: %lld primitives, %lld dropped (%lld at level 2 on the same scenes), "
           "%llu pairs bound %llu tiles\n", T.prims, T.drops, drops2,
           (unsigned long long)Hs.n.pairRecorded, (unsigned long long)Hs.n.pairTiles);
    CHECK_EQ_I(T.violations, 0);
    CHECK_EQ_I(T.invBreaches, 0);
    CHECK_EQ_I(T.offStateDrops, 0);
    CHECK(T.drops > drops2, "pairs drop more than level 2");
}

/* ---- the checker has teeth ----------------------------------------------------- */

TEST(checker_catches_pairs_on_a_chip_that_is_not_watertight)
{
    run_opts o = { GHSR_JIT, GHSR_SNAP, 0, 0, 0 };      /* edge samples drawn by neither */
    T.quiet = 1;
    run_scenes(800, &o, 3, 0x0f0f0f0ff0f0f0f0ull);
    T.quiet = 0;
    printf("        level 3 without M6: %lld violations, %lld invariant breaches\n",
           T.violations, T.invBreaches);
    CHECK(T.violations + T.invBreaches > 0, "pairs rely on M6 - and the checker sees it");
}


#define MUT_JIT  (GHSR_JIT + 0.75)
#define MUT_SNAP 2.0

TEST(checker_catches_a_model_past_the_jitter_tolerance)
{
    run_opts o = { MUT_JIT, GHSR_SNAP, 0, 0, -1 };
    T.quiet = 1;
    run_scenes(400, &o, 2, 0x1234567887654321ull);
    T.quiet = 0;
    printf("        jitter %.2f (> %.2f): %lld violations, %lld invariant breaches\n",
           MUT_JIT, GHSR_JIT, T.violations, T.invBreaches);
    CHECK(T.violations + T.invBreaches > 0, "samples moved past GHSR_JIT are caught");
}

TEST(checker_catches_a_stale_aactrl_past_the_tolerance)
{
    run_opts o = { MUT_JIT, GHSR_SNAP, 0, 0, -1, 2 };  /* every SLI chip its own offset */
    T.quiet = 1;
    run_scenes(400, &o, 2, 0x0ff5e7a11c0ffee5ull);
    T.quiet = 0;
    printf("        per-chip offsets to %.2f (> %.2f): %lld violations, %lld invariant breaches\n",
           MUT_JIT, GHSR_JIT, T.violations, T.invBreaches);
    CHECK(T.violations + T.invBreaches > 0, "per-chip offsets past GHSR_JIT are caught");
}

TEST(checker_catches_a_model_past_the_snap)
{
    run_opts o = { GHSR_JIT, MUT_SNAP, 0, 0, -1 };
    T.quiet = 1;
    run_scenes(500, &o, 2, 0x2468ace013579bdfull);
    T.quiet = 0;
    printf("        snap %.1f (> %.3f): %lld violations, %lld invariant breaches\n",
           MUT_SNAP, GHSR_SNAP, T.violations, T.invBreaches);
    CHECK(T.violations + T.invBreaches > 0, "a snap bigger than GHSR_SNAP is caught");
}

TEST(checker_catches_a_culler_without_its_error_margin)
{
    run_opts o = { GHSR_JIT, GHSR_SNAP, 0, 1, -1 };
    T.quiet = 1;
    run_scenes(400, &o, 2, 0x7777aaaa5555ccccull);
    T.quiet = 0;
    printf("        eAbs = eStep = 0: %lld violations, %lld invariant breaches\n",
           T.violations, T.invBreaches);
    CHECK(T.violations + T.invBreaches > 0, "a culler without the depth error margin is caught");
}

TEST(checker_catches_a_missing_clear_reset)
{
    run_opts o = { GHSR_JIT, GHSR_SNAP, 1, 0, -1 };
    T.quiet = 1;
    run_scenes(400, &o, 2, 0x3141592653589793ull);
    T.quiet = 0;
    printf("        no reset at a clear: %lld violations, %lld invariant breaches\n",
           T.violations, T.invBreaches);
    CHECK(T.violations + T.invBreaches > 0, "a grid that survives a clear is caught");
}

/* ---- (b) deterministic: it does drop what is hidden ------------------------------ */

static void det_setup_wh(int lowerLeft, int is32, int level, int w, int h)
{
    memset(&C, 0, sizeof(C));
    C.W = w; C.H = h;
    C.lowerLeft = lowerLeft;
    C.is32 = is32;
    C.zoffBytes = 8;
    C.snap = GHSR_SNAP;
    sim_mode(&C);
    rs = 7;
    base_state();
    C.zfunc = 3;
    C.cull = GHSR_CULL_DISABLE;
    C.clipLR = (unsigned)C.W;
    C.clipBT = (unsigned)C.H;
    ghsr_init(&Hs, level, 1024, 0);
    CHECK(ghsr_screen(&Hs, C.W, C.H), "screen");
    validate();
    ghsr_reset(&Hs, GHSR_WHY_CLEAR);
}

static void det_setup(int lowerLeft, int is32, int level) { det_setup_wh(lowerLeft, is32, level, 128, 96); }

/* the frame's clear on the model chip too, for the tests that draw on it
 * (submit_tri / submit_list) - and a fresh tally */
static void det_clear(void)
{
    int X, m;
    for (m = -1; m <= C.H; m++)
        for (X = 0; X < C.W; X++)
            *zat(&C, X, m) = (long long)C.zMax;
    ghsr_reset(&Hs, GHSR_WHY_CLEAR);
    memset(&T, 0, sizeof(T));
}

/* The screen and a guard band of g pixels each side, two triangles at depth z:
 * (-g,-g) (W+g,-g) (W+g,H+g) and (-g,-g) (W+g,H+g) (-g,H+g). With g = 0 it is
 * the screen exactly, as Mesa's clipper leaves it - which bounds no tile on
 * the screen's border, because a stale aaCtrl may put a border pixel's sample
 * up to a pixel outside the screen (ghsr.h M1, the stale_aactrl_* tests). */
#define DET_G 8.0
static void det_occluder_g(double z, double g)
{
    float v[4 * VF];
    put_vtx(v + 0 * VF, -g, -g, z);
    put_vtx(v + 1 * VF, C.W + g, -g, z);
    put_vtx(v + 2 * VF, C.W + g, C.H + g, z);
    put_vtx(v + 3 * VF, -g, C.H + g, z);
    CHECK_EQ_I(ghsr_tri(&Hs, v, v + VF, v + 2 * VF, C.cull, 1), 0);
    CHECK_EQ_I(ghsr_tri(&Hs, v, v + 2 * VF, v + 3 * VF, C.cull, 1), 0);
}

static void det_occluder(double z) { det_occluder_g(z, DET_G); }

static int det_tri(double x0, double y0, double x1, double y1, double x2, double y2, double z)
{
    float v[3 * VF];
    put_vtx(v + 0 * VF, x0, y0, z);
    put_vtx(v + 1 * VF, x1, y1, z);
    put_vtx(v + 2 * VF, x2, y2, z);
    return ghsr_tri(&Hs, v, v + VF, v + 2 * VF, C.cull, 1);
}

/* The screen (0,0)-(128,96) with an 8-pixel guard band, drawn as two
 * triangles: T1 (-8,-8)(W+8,-8)(W+8,H+8) bounds tiles (2,0) (3,0) (3,1), T2
 * (-8,-8)(W+8,H+8)(-8,H+8) bounds (0,1) (0,2) (1,2). The six tiles the
 * diagonal crosses are fully inside neither: no single triangle covers them. */
static int bounded(int tx, int ty) { return Hs.bound[ty * GHSR_MAXT + tx] != GHSR_EMPTY; }

TEST(drops_triangles_behind_a_full_screen_occluder_both_origins_both_depths)
{
    int ll, d32;
    for (ll = 0; ll < 2; ll++)
        for (d32 = 0; d32 < 2; d32++) {
            double u = d32 ? 256.0 : 1.0;
            det_setup(ll, d32, 2);
            det_occluder(1000 * u);
            CHECK_EQ_I(Hs.n.triRecorded, 2);
            CHECK_EQ_I(ghsr_covered(&Hs), 6);
            CHECK(bounded(2, 0) && bounded(3, 0) && bounded(3, 1), "T1's tiles, the screen edge included");
            CHECK(bounded(0, 1) && bounded(0, 2) && bounded(1, 2), "T2's tiles, the screen edge included");
            CHECK(!bounded(0, 0) && !bounded(1, 1) && !bounded(2, 2), "the diagonal's tiles are not");
            CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 30000 * u), 1);    /* behind, tiles (3,0)(3,1) */
            CHECK_EQ_I(det_tri(126, 1, 127.5, 1, 126, 3, 30000 * u), 1);   /* the screen's corner */
            /* behind T2, at the edges (the lower-left origin's y clip takes
             * row 96 as writable: within a pixel of it, nothing is dropped) */
            CHECK_EQ_I(det_tri(2, 66, 60, 93, 0.5, 95.3, 30000 * u), 1);
            CHECK_EQ_I(det_tri(2, 66, 60, 93, 0.5, 95.9, 30000 * u), !ll);
            CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 500 * u), 0);     /* in front */
            CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 1000 * u + 1), 0);  /* inside the margin */
            CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 1000 * u + (d32 ? 80 : 12)), 1); /* just past it */
            CHECK_EQ_I(det_tri(10, 5, 30, 5, 10, 25, 30000 * u), 0);       /* a diagonal tile: kept */
            CHECK_EQ_I(det_tri(0, 0, 128, 0, 0, 96, 30000 * u), 0);        /* touches unbounded tiles */
            CHECK_EQ_I(det_tri(120, 90, 140, 90, 120, 110, 30000 * u), 0); /* past the screen */
            /* a clear empties it */
            ghsr_reset(&Hs, GHSR_WHY_CLEAR);
            CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 30000 * u), 0);
        }
}

TEST(level3_pairs_bound_the_diagonal)
{
    det_setup(1, 0, 3);
    det_occluder(1000);
    CHECK_EQ_I(ghsr_covered(&Hs), 12);
    CHECK_EQ_I(Hs.n.pairRecorded, 1);
    CHECK_EQ_I(det_tri(10, 5, 30, 5, 10, 25, 30000), 1);         /* a diagonal tile: dropped now */
    /* the whole screen - all but its edge rows: with the lower-left origin rows
     * -1 and 96 may be written (ghsr.h M3), and nothing whose samples can
     * reach them (within GHSR_JIT + GHSR_SNAP of the edge) is dropped */
    CHECK_EQ_I(det_tri(0, 0.7, 128, 0.7, 0, 95.3, 30000), 1);
    CHECK_EQ_I(det_tri(0, 0, 128, 0, 0, 96, 30000), 0);
    /* anything between the two halves breaks the pair */
    ghsr_reset(&Hs, GHSR_WHY_CLEAR);
    {
        const double g = DET_G;
        float v[4 * VF];
        put_vtx(v + 0 * VF, -g, -g, 1000); put_vtx(v + 1 * VF, C.W + g, -g, 1000);
        put_vtx(v + 2 * VF, C.W + g, C.H + g, 1000); put_vtx(v + 3 * VF, -g, C.H + g, 1000);
        CHECK_EQ_I(ghsr_tri(&Hs, v, v + VF, v + 2 * VF, C.cull, 1), 0);
        validate();                                               /* a validation in between */
        CHECK_EQ_I(ghsr_tri(&Hs, v, v + 2 * VF, v + 3 * VF, C.cull, 1), 0);
        CHECK_EQ_I(ghsr_covered(&Hs), 6);
        /* two triangles that do not share an edge make no pair */
        ghsr_reset(&Hs, GHSR_WHY_CLEAR);
        CHECK_EQ_I(ghsr_tri(&Hs, v, v + VF, v + 2 * VF, C.cull, 1), 0);
        {
            float w[3 * VF];                                      /* (-g,-g) not bit-identical */
            put_vtx(w + 0 * VF, -g + 0.001, -g, 1000); put_vtx(w + 1 * VF, C.W + g, C.H + g, 1000);
            put_vtx(w + 2 * VF, -g, C.H + g, 1000);
            CHECK_EQ_I(ghsr_tri(&Hs, w, w + VF, w + 2 * VF, C.cull, 1), 0);
        }
        CHECK_EQ_I(ghsr_covered(&Hs), 6);
        CHECK_EQ_I(Hs.n.pairRecorded, 1);                         /* still only the first one */
    }
    /* level 2 never pairs */
    det_setup(1, 0, 2);
    det_occluder(1000);
    CHECK_EQ_I(ghsr_covered(&Hs), 6);
    CHECK_EQ_I(Hs.n.pairRecorded, 0);
}

TEST(drops_a_hidden_quad_fan_and_names_its_tail)
{
    float v[6 * VF];
    int idx[3];
    det_setup(1, 0, 2);
    det_occluder(2000);
    put_vtx(v + 0 * VF, 100, 4, 50000);
    put_vtx(v + 1 * VF, 124, 6, 50000);
    put_vtx(v + 2 * VF, 122, 58, 51000);
    put_vtx(v + 3 * VF, 99, 60, 52000);
    CHECK_EQ_I(ghsr_list(&Hs, 1, 0, 4, v, 0, VF, C.cull, 1), 1);
    CHECK_EQ_I(Hs.n.listDropped, 1);
    CHECK_EQ_I(Hs.n.listTriDropped, 2);
    /* *_CONTINUE is never dropped */
    CHECK_EQ_I(ghsr_list(&Hs, 1, 1, 4, v, 0, VF, C.cull, 1), 0);
    /* in front: drawn */
    put_vtx(v + 0 * VF, 100, 4, 100);
    CHECK_EQ_I(ghsr_list(&Hs, 1, 0, 4, v, 0, VF, C.cull, 1), 0);
    /* the tail keeps the setup unit's vertices and strip parity */
    CHECK_EQ_I(ghsr_tail(1, 4, idx), 2); CHECK_EQ_I(idx[0], 0); CHECK_EQ_I(idx[1], 3);
    CHECK_EQ_I(ghsr_tail(1, 5, idx), 3); CHECK_EQ_I(idx[0], 0); CHECK_EQ_I(idx[1], 3); CHECK_EQ_I(idx[2], 4);
    CHECK_EQ_I(ghsr_tail(0, 4, idx), 2); CHECK_EQ_I(idx[0], 2); CHECK_EQ_I(idx[1], 3);
    CHECK_EQ_I(ghsr_tail(0, 3, idx), 3); CHECK_EQ_I(idx[0], 0); CHECK_EQ_I(idx[1], 1); CHECK_EQ_I(idx[2], 2);
    CHECK_EQ_I(ghsr_tail(0, 7, idx), 3); CHECK_EQ_I(idx[0], 4); CHECK_EQ_I(idx[2], 6);
}

TEST(level1_tests_only_large_primitives)
{
    unsigned long long t0;
    det_setup(0, 0, 1);                            /* min area 1024 pixels */
    det_occluder(1000);                            /* (its two halves are tested: large) */
    t0 = Hs.n.triTested;
    CHECK_EQ_I(det_tri(100, 5, 110, 5, 100, 15, 30000), 0);       /* ~11x11 samples: not tested */
    CHECK_EQ_I(Hs.n.triTested - t0, 0);
    CHECK_EQ_I(det_tri(97, 2, 127, 2, 126, 62, 30000), 1);        /* ~31x61: tested, dropped */
    CHECK_EQ_I(Hs.n.triTested - t0, 1);
    det_setup(0, 0, 2);                            /* level 2 tests the small one too */
    det_occluder(1000);
    CHECK_EQ_I(det_tri(100, 5, 110, 5, 100, 15, 30000), 1);
}

TEST(only_less_and_lequal_plain_z_cull_and_bad_states_empty_the_grid)
{
    det_setup(0, 0, 2);
    det_occluder(1000);
    CHECK(Hs.cull && Hs.record, "LEQUAL, writes, plain Z: cull and record");
    CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 30000), 1);
    /* EQUAL (multi-pass): no cull, but the grid stays */
    C.zfunc = 2; validate();
    CHECK(!Hs.cull, "EQUAL: no cull");
    CHECK(Hs.dx0 <= Hs.dx1, "EQUAL keeps the grid");
    CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 30000), 0);
    /* GREATER with writes: the grid is emptied at the validation */
    C.zfunc = 4; validate();
    CHECK(Hs.dx0 > Hs.dx1, "GREATER + writes empties the grid");
    C.zfunc = 3; validate(); det_occluder(1000);
    /* ALWAYS without writes: harmless, kept */
    C.zfunc = 7; C.zwrite = 0; validate();
    CHECK(Hs.dx0 <= Hs.dx1, "ALWAYS without writes keeps the grid");
    C.zwrite = 1; validate();
    CHECK(Hs.dx0 > Hs.dx1, "ALWAYS with writes empties it");
    C.zfunc = 3; validate(); det_occluder(1000);
    /* depth test off with writes */
    C.zenable = 0; validate();
    CHECK(Hs.dx0 > Hs.dx1, "depth test off + writes empties it");
    C.zenable = 1; validate(); det_occluder(1000);
    /* bias: no cull, no record, grid kept (LEQUAL writes only lower) */
    C.bias = 4; validate();
    CHECK(!Hs.cull && !Hs.record, "bias: hands off");
    CHECK(Hs.dx0 <= Hs.dx1, "bias keeps the grid");
    C.bias = 0; validate();
    /* W buffer: a different encoding - emptied (signature), no cull */
    C.wbuf = 1; validate();
    CHECK(!Hs.cull && Hs.dx0 > Hs.dx1, "W buffer: emptied, no cull");
    C.wbuf = 0; validate(); det_occluder(1000);
    /* occluder conditions */
    C.alphaTest = 1; validate();
    CHECK(Hs.cull && !Hs.record, "alpha test: cull yes, record no");
    C.alphaTest = 0; C.blend = 1; validate();
    CHECK(Hs.cull && !Hs.record, "blending: record no (the task's rule)");
    C.blend = 0; C.zwrite = 0; validate();
    CHECK(Hs.cull && !Hs.record, "no depth writes: record no");
    C.zwrite = 1; C.chroma = 1; validate();
    CHECK(Hs.cull && !Hs.record, "chroma key: record no");
    C.chroma = 0; C.stipple = 1; validate();
    CHECK(Hs.cull && !Hs.record, "stipple: record no");
    C.stipple = 0; C.stencilOn = 2; validate();
    CHECK(!Hs.cull && !Hs.record, "stencil write mask: hands off");
    C.stencilOn = 1; validate();
    CHECK(!Hs.cull && !Hs.record, "stencil test: hands off");
    C.stencilOn = 0; C.pixelSample = 2; validate();
    CHECK(!Hs.cull && Hs.dx0 > Hs.dx1, "AA: emptied, hands off");
    C.pixelSample = 1; C.sli = 4; Hs.allowSli = 0; validate();
    CHECK(!Hs.cull, "SLI without FX_GLIDE_HSR_SLI: hands off");
    Hs.allowSli = 1; validate();
    CHECK(Hs.cull, "SLI with FX_GLIDE_HSR_SLI=1: on");
    C.sli = 1; C.taa = 1; validate();
    CHECK(!Hs.cull, "temporal AA: hands off");
    C.taa = 0; C.zEnabled = 0; validate();
    CHECK(!Hs.cull, "no GR_PARAM_Z: hands off");
    C.zEnabled = 1; C.tbuf = 1; validate();
    CHECK(!Hs.cull, "render to texture: hands off");
    C.tbuf = 0; C.windowed = 1; validate();
    CHECK(!Hs.cull, "windowed: hands off");
    C.windowed = 0; C.clipCoords = 1; validate();
    CHECK(!Hs.cull, "clip coordinates: hands off");
    C.clipCoords = 0; validate();
    CHECK(Hs.cull && Hs.record, "back to the base state");
    /* a scissor change empties the grid */
    det_occluder(1000);
    C.clipLR = (10u << 16) | 100u; validate();
    CHECK(Hs.dx0 > Hs.dx1, "a clip change empties the grid");
    /* recordOk = 0 (texture chroma / chip mask at draw time) */
    C.clipLR = (unsigned)C.W; validate();
    {
        float v[4 * VF];
        put_vtx(v + 0 * VF, 0, 0, 900); put_vtx(v + 1 * VF, C.W, 0, 900);
        put_vtx(v + 2 * VF, C.W, C.H, 900);
        CHECK_EQ_I(ghsr_tri(&Hs, v, v + VF, v + 2 * VF, C.cull, 0), 0);
        CHECK(Hs.dx0 > Hs.dx1, "recordOk = 0 records nothing");
    }
    /* an LFB write lock: hands off until the unlock */
    det_occluder(1000);
    ghsr_reset(&Hs, GHSR_WHY_LFB); Hs.lfbLock = 1;
    det_occluder(1000);
    CHECK(Hs.dx0 > Hs.dx1, "nothing recorded under a write lock");
    CHECK_EQ_I(det_tri(100, 5, 125, 10, 110, 60, 30000), 0);
    Hs.lfbLock = 0;
    /* GR_AA_MULTI_SAMPLE taints the session */
    det_occluder(1000);
    Hs.tainted = 1; validate();
    CHECK(!Hs.cull, "tainted: hands off");
}

TEST(a_culled_triangle_is_never_an_occluder)
{
    float v[4 * VF];
    const double g = DET_G;
    det_setup(0, 0, 2);
    C.cull = GHSR_CULL_NEGATIVE;
    put_vtx(v + 0 * VF, -g, -g, 1000); put_vtx(v + 1 * VF, C.W + g, -g, 1000);
    put_vtx(v + 2 * VF, C.W + g, C.H + g, 1000);
    /* (-g,-g) (W+g,-g) (W+g,H+g): positive area in Glide's formula - kept by
     * CULL_NEGATIVE */
    CHECK_EQ_I(ghsr_tri(&Hs, v, v + VF, v + 2 * VF, C.cull, 1), 0);
    CHECK_EQ_I(Hs.n.triRecorded, 1);
    ghsr_reset(&Hs, GHSR_WHY_CLEAR);
    /* the same triangle wound the other way is culled by Glide: not recorded */
    CHECK_EQ_I(ghsr_tri(&Hs, v, v + 2 * VF, v + VF, C.cull, 1), 0);
    CHECK_EQ_I(Hs.n.triRecorded, 1);
    CHECK(Hs.dx0 > Hs.dx1, "a back face bounds nothing");
    /* strips/fans with culling on are never recorded (the chip's rule) */
    put_vtx(v + 3 * VF, -g, C.H + g, 1000);
    CHECK_EQ_I(ghsr_list(&Hs, 1, 0, 4, v, 0, VF, C.cull, 1), 0);
    CHECK_EQ_I(Hs.n.listRecorded, 0);
}

/* ---- (c) level 0 is inert --------------------------------------------------------- */

TEST(level0_does_nothing)
{
    ghsr_t z;
    ghsr_regs r;
    float v[4 * VF];
    int i, all7f = 1;
    det_setup(0, 0, 0);
    ghsr_init(&z, 0, 0, 1);
    CHECK_EQ_I(ghsr_screen(&z, 128, 96), 1);
    regs_of(&C, &r);
    ghsr_classify(&z, &r);
    CHECK(!z.cull && !z.record, "level 0 never culls or records");
    put_vtx(v + 0 * VF, 0, 0, 1000); put_vtx(v + 1 * VF, 128, 0, 1000);
    put_vtx(v + 2 * VF, 128, 96, 1000); put_vtx(v + 3 * VF, 0, 96, 1000);
    for (i = 0; i < 4; i++) {
        CHECK_EQ_I(ghsr_tri(&z, v, v + VF, v + 2 * VF, 0, 1), 0);
        CHECK_EQ_I(ghsr_list(&z, 1, 0, 4, v, 0, VF, 0, 1), 0);
    }
    /* even forced on, a level-0 struct refuses */
    z.cull = z.record = 1;
    CHECK_EQ_I(ghsr_tri(&z, v, v + VF, v + 2 * VF, 0, 1), 0);
    CHECK_EQ_I(ghsr_list(&z, 1, 0, 4, v, 0, VF, 0, 1), 0);
    for (i = 0; i < GHSR_MAXT * GHSR_MAXT; i++)
        if (z.bound[i] != GHSR_EMPTY) all7f = 0;
    CHECK(all7f, "level 0: the grid stays empty");
    CHECK_EQ_U(z.n.triSeen + z.n.listSeen + z.n.triRecorded + z.n.triDropped, 0);
}

TEST(the_error_model_constants_are_the_models)
{
    det_setup(0, 0, 2);
    CHECK(Hs.eAbs == C.eAbs && Hs.eStep == C.eStep && Hs.zMax == 65535.0, "16-bit Z: 20.12");
    det_setup(0, 1, 2);
    CHECK(Hs.eAbs == C.eAbs && Hs.eStep == C.eStep && Hs.zMax == 16777215.0, "24-bit Z: 28.4");
    CHECK(GHSR_SNAP >= 2.0 / 16.0, "the snap allowance covers 12.4 twice");
    CHECK(GHSR_TILE == 32, "32x32 tiles");
}

static int samples_of(double x0, double x1, double y0, double y1, int *sx0, int *sx1, int *sy0, int *sy1)
{
    ghsr_box b;
    b.xmin = (float)x0; b.xmax = (float)x1; b.ymin = (float)y0; b.ymax = (float)y1;
    b.zmin = b.zmax = 0.0f;
    return ghsr_samples(&Hs, &b, sx0, sx1, sy0, sy1);
}

TEST(sample_ranges_are_conservative_at_integer_edges)
{
    int x0 = -999, x1 = -999, y0 = -999, y1 = -999, X, ok = 1;
    det_setup(0, 0, 2);
    /* [0, 128] x [0, 96]: every pixel */
    CHECK(samples_of(0.0, 128.0, 0.0, 96.0, &x0, &x1, &y0, &y1), "samples");
    CHECK_EQ_I(x0, 0); CHECK_EQ_I(x1, 127); CHECK_EQ_I(y0, 0); CHECK_EQ_I(y1, 95);
    /* a box between two sample columns still reaches both neighbours (jitter) */
    CHECK(samples_of(10.6, 10.7, 20.6, 20.7, &x0, &x1, &y0, &y1), "small box");
    CHECK(x0 <= 10 && x1 >= 10, "the left neighbour");
    /* brute force: every column whose sample (X + 0.5 + j, |j| <= JIT) can
     * fall within a snap of [a, b] is inside the range, for boxes on a fine
     * grid of positions - the float path included */
    for (X = 0; X < 4000 && ok; X++) {
        double a = 1.0 + X * (1.0 / 64.0) + 0.0001 * (X % 7), b = a + (X % 13) * 0.37;
        int k;
        if (!samples_of(a, b, 10, 20, &x0, &x1, &y0, &y1)) continue;
        for (k = 0; k < 120; k++) {
            double lo = k + 0.5 - GHSR_JIT, hi = k + 0.5 + GHSR_JIT;
            int reachable = !(hi < a - GHSR_SNAP || lo > b + GHSR_SNAP);
            if (reachable && (k < x0 || k > x1)) { ok = 0; break; }
        }
    }
    CHECK(ok, "the sample range never misses a reachable column");
    /* the lower-left origin widens the y clip by a row each side */
    det_setup(1, 0, 2);
    CHECK_EQ_I(Hs.cy0, -1);
    CHECK_EQ_I(Hs.cy1, 97);
}

/* ---- a stale aaCtrl: the review of 2026-12-15 (ghsr.h M1) -------------------------
 * The first build's GHSR_JIT (0.25) claimed to cover a killed AA client's
 * jitter and did not. Every test below fails against that build's ghsr.h
 * (fork be8c774) and passes with GHSR_JIT 1.0. */

TEST(stale_aactrl_rows_match_the_traces_and_fit_the_tolerance)
{
    double mx = 0.0, mxAll = 0.0;
    int i, r, k, j, traced = 0;
    const int ntr = (int)(sizeof(AA_TRACED) / sizeof(AA_TRACED[0]));

    /* every string Glide can turn into a jitter field */
    for (i = 0; i < AA_NSTR; i++) {
        double v = fabs(aa_px(aa_field(AA_STR[i].name)));
        if (v > mxAll) mxAll = v;
    }
    /* the four-chip rows - and, for 10/11/12, the words .124's Glide wrote */
    for (r = 0; r < AA_NROWS; r++)
        for (k = 0; k < 4; k++) {
            unsigned w = aa_word(&AA_ROWS[r], k);
            for (j = 0; j < 4; j++) {          /* primary X, Y; secondary X, Y */
                double v = fabs(aa_px(w >> (7 * j)));
                if (v > mx) mx = v;
            }
            for (j = 0; j < ntr; j++)
                if (AA_TRACED[j].row == AA_ROWS[r].row) {
                    if (w != AA_TRACED[j].w[k])
                        fprintf(stderr, "    row %d chip %d: built 0x%08x, traced 0x%08x\n",
                                AA_ROWS[r].row, k, w, AA_TRACED[j].w[k]);
                    CHECK_EQ_U(w, AA_TRACED[j].w[k]);
                    traced++;
                }
        }
    printf("        largest stale vertex offset: rows 7-12 %.4f px, any jitter string %.4f px; "
           "GHSR_JIT %.4f\n", mx, mxAll, GHSR_JIT);
    CHECK_EQ_I(traced, 12);
    CHECK(mx == AA_STALE_MAX && mxAll == AA_STALE_MAX, "the largest offset Glide can leave is 14/16 px");
    CHECK(GHSR_JIT >= AA_STALE_MAX + 2.0 / 16.0, "GHSR_JIT covers a stale aaCtrl, with a margin");
    /* bit 28 (AA_ENABLE, a second draw into the dead session's secondary
     * buffers - outside the model, M5): the killed 8x client leaves it, 2x/4x do not */
    for (k = 0; k < 4; k++) {
        CHECK(!(AA_TRACED[0].w[k] & (1u << 28)) && !(AA_TRACED[1].w[k] & (1u << 28)),
              "a killed 2x/4x client leaves no AA_ENABLE");
        CHECK((AA_TRACED[2].w[k] & (1u << 28)) != 0, "a killed 8x client leaves AA_ENABLE");
    }
}

/* The review's case. An occluder over x in [-60, 31.95] and a triangle behind
 * it whose right edge is x = 32.05. The first build bounded tile (0,0) with
 * that occluder, took the triangle's last sample column as 31 and dropped it -
 * but a stale +6/16 px vertex offset (rows 8/9 chip 1, rows 11/12 chip 0)
 * moves pixel 32's sample to 32.125: inside the triangle (right edge snapped
 * to 32.175, within GHSR_SNAP), outside the occluder (32.075), in tile (1,0),
 * which nothing bounds. The triangle had a visible pixel. */
TEST(stale_aactrl_the_reviews_occludee_is_kept)
{
    float o[4 * VF], t[3 * VF];
    long long z;
    det_setup(0, 0, 2);
    det_clear();
    C.jx = -6.0 / 16.0;
    C.snapMode = 5;
    put_vtx(o + 0 * VF, -60, -60, 1000); put_vtx(o + 1 * VF, 31.95, -60, 1000);
    put_vtx(o + 2 * VF, 31.95, 155, 1000); put_vtx(o + 3 * VF, -60, 155, 1000);
    submit_tri(o, o + VF, o + 2 * VF);
    submit_tri(o, o + 2 * VF, o + 3 * VF);
    CHECK(!bounded(0, 0) && !bounded(1, 0), "no 32-pixel tile under a 31.95-pixel occluder");
    put_vtx(t + 0 * VF, 20, 15, 30000); put_vtx(t + 1 * VF, 32.05, 5, 30000);
    put_vtx(t + 2 * VF, 32.05, 25, 30000);
    submit_tri(t, t + VF, t + 2 * VF);
    CHECK_EQ_I(T.drops, 0);
    CHECK_EQ_I(T.violations, 0);
    CHECK_EQ_I(T.invBreaches, 0);
    z = *zat(&C, 32, 15);
    CHECK(z >= 30000 && z < 30100, "pixel (32,15) holds the triangle - the pixel the first build lost");
}

/* What Mesa's clipper sends: an occluder ending exactly at the screen edge.
 * Under a stale row a border pixel's sample sits up to 14/16 px outside the
 * screen, where that occluder never reaches, so no border tile may be bounded
 * by it (the first build bounded them: an invariant breach, then drops). A
 * guard band (vertices past the edge) still bounds them. The three traced
 * rows, both signs, both origins, every chip on 2-line SLI bands. */
TEST(stale_aactrl_screen_edge_occluder_bounds_no_border_tile)
{
    int r, sgn, ll, g, k;
    long long borderSeen = 0, innerSeen = 0, edgeDrops = 0;

    for (r = 0; r < AA_NROWS; r++) {
        if (AA_ROWS[r].row < 10) continue;            /* the traced rows 10/11/12 */
        for (sgn = 0; sgn < 2; sgn++)
            for (ll = 0; ll < 2; ll++)
                for (g = 0; g < 2; g++) {
                    float v[3 * VF];
                    int tx, ty, border = 0, inner = 0;
                    long long d0;
                    det_setup_wh(ll, 0, 2, 256, 192);
                    det_clear();
                    C.nb = 4;
                    C.bandH = 2;
                    for (k = 0; k < 4; k++) {
                        C.bjx[k] = (sgn ? 1.0 : -1.0) * aa_px(aa_field(AA_ROWS[r].x[k * 2]));
                        C.bjy[k] = (sgn ? 1.0 : -1.0) * aa_px(aa_field(AA_ROWS[r].y[k * 2]));
                    }
                    {
                        const double G = g ? DET_G : 0.0;
                        float q[4 * VF];
                        put_vtx(q + 0 * VF, -G, -G, 1000); put_vtx(q + 1 * VF, C.W + G, -G, 1000);
                        put_vtx(q + 2 * VF, C.W + G, C.H + G, 1000);
                        put_vtx(q + 3 * VF, -G, C.H + G, 1000);
                        submit_tri(q, q + VF, q + 2 * VF);
                        submit_tri(q, q + 2 * VF, q + 3 * VF);
                    }
                    for (ty = 0; ty < Hs.tilesY; ty++)
                        for (tx = 0; tx < Hs.tilesX; tx++) {
                            int edge = tx == 0 || ty == 0 || tx == Hs.tilesX - 1 || ty == Hs.tilesY - 1;
                            if (!bounded(tx, ty)) continue;
                            if (edge) border++; else inner++;
                        }
                    if (!g)
                        CHECK_EQ_I(border, 0);                /* clipped to the screen */
                    else
                        CHECK(border > 0, "a guard band still bounds border tiles");
                    CHECK(inner > 0, "interior tiles are bounded");
                    borderSeen += border;
                    innerSeen += inner;
                    /* a sliver on the left edge, behind: kept with g = 0, dropped with a guard band */
                    put_vtx(v + 0 * VF, 0, 40, 30000); put_vtx(v + 1 * VF, 6, 40, 30000);
                    put_vtx(v + 2 * VF, 0, 70, 30000);
                    d0 = T.drops;
                    submit_tri(v, v + VF, v + 2 * VF);
                    CHECK_EQ_I(T.drops - d0, g ? 1 : 0);
                    edgeDrops += T.drops - d0;
                    CHECK_EQ_I(T.violations, 0);
                    CHECK_EQ_I(T.invBreaches, 0);
                }
    }
    printf("        traced rows 10-12, both signs and origins: border tiles bounded only past the edge "
           "(%lld), interior %lld, edge slivers dropped %lld/12\n", borderSeen, innerSeen, edgeDrops);
}

/* The review's exhaustive record check, as a test: big and thin random
 * triangles on 1024x768; every tile a triangle bounds is checked at the four
 * corners of its samples' rectangle grown by the largest stale offset
 * (AA_STALE_MAX each way: it holds every sample of every chip) against all 64
 * extreme snaps (every vertex coordinate +-GHSR_SNAP): each corner strictly
 * inside the snapped triangle, and the depth written there at most the tile's
 * bound. (The triangle is convex and the plane linear, so the corners decide;
 * an edge function is multilinear in the vertex coordinates, so the extreme
 * snaps decide coverage.) The first build failed it - the review's tile
 * (11,15) of (995.621,-63)(271.086,618.09)(293.081,490.333) was bounded with
 * the sample (383.875, 511.875) outside the triangle snapped by -0.125. */
static int in_strict(const double *xs, const double *ys, double px, double py)
{
    double s2 = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0]);
    int k;
    if (s2 == 0.0) return 0;
    for (k = 0; k < 3; k++) {
        const int n = (k + 1) % 3;
        const double e = ((xs[n] - xs[k]) * (py - ys[k]) - (ys[n] - ys[k]) * (px - xs[k])) *
                         (s2 > 0.0 ? 1.0 : -1.0);
        if (e <= 0.0) return 0;
    }
    return 1;
}

static int record_holds(const ghsr_t *h, const ghsr_tri_t *t, double e, double J, int *tiles)
{
    int tx, ty, c, sm, k;
    for (ty = 0; ty < h->tilesY; ty++)
        for (tx = 0; tx < h->tilesX; tx++) {
            const int b = h->bound[ty * GHSR_MAXT + tx];
            const int px1 = tx * 32 + 32 < h->scrW ? tx * 32 + 32 : h->scrW;
            const int py1 = ty * 32 + 32 < h->scrH ? ty * 32 + 32 : h->scrH;
            double rx[2], ry[2];
            if (b == GHSR_EMPTY) continue;
            (*tiles)++;
            rx[0] = tx * 32 + 0.5 - J; rx[1] = px1 - 0.5 + J;
            ry[0] = ty * 32 + 0.5 - J; ry[1] = py1 - 0.5 + J;
            for (c = 0; c < 4; c++)
                for (sm = 0; sm < 64; sm++) {
                    double xs[3], ys[3], s2, gx, gy, p;
                    const double px = rx[c & 1], py = ry[c >> 1];
                    for (k = 0; k < 3; k++) {
                        xs[k] = t->x[k] + (((sm >> (2 * k)) & 1) ? GHSR_SNAP : -GHSR_SNAP);
                        ys[k] = t->y[k] + (((sm >> (2 * k + 1)) & 1) ? GHSR_SNAP : -GHSR_SNAP);
                    }
                    if (!in_strict(xs, ys, px, py)) {
                        fprintf(stderr, "    COVERAGE: tile %d,%d bound %d, sample (%g,%g) outside snap %d "
                                "of (%g,%g)(%g,%g)(%g,%g)\n", tx, ty, b, px, py, sm,
                                t->x[0], t->y[0], t->x[1], t->y[1], t->x[2], t->y[2]);
                        return 0;
                    }
                    s2 = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0]);
                    gx = ((t->z[1] - t->z[0]) * (ys[2] - ys[0]) - (t->z[2] - t->z[0]) * (ys[1] - ys[0])) / s2;
                    gy = ((xs[1] - xs[0]) * (t->z[2] - t->z[0]) - (xs[2] - xs[0]) * (t->z[1] - t->z[0])) / s2;
                    p = t->z[0] + gx * (px - xs[0]) + gy * (py - ys[0]);
                    if (floor(p + e) > (double)b) {
                        fprintf(stderr, "    DEPTH: tile %d,%d bound %d < written %.3f\n",
                                tx, ty, b, floor(p + e));
                        return 0;
                    }
                }
        }
    return 1;
}

TEST(stale_aactrl_every_recorded_tile_holds_at_every_offset)
{
    static ghsr_t h;                 /* its own grid: Hs is the scenes' */
    const int W = 1024, Hgt = 768;
    ghsr_regs r;
    int it, recs = 0, tiles = 0, bad = 0;

    rs = 88172645463325252ull;
    for (it = 0; it < 3000 && bad < 3; it++) {
        float v[3][VF];
        ghsr_tri_t t;
        double zb, span, ext;
        int i;
        ghsr_init(&h, 2, 0, 0);
        ghsr_screen(&h, W, Hgt);
        memset(&r, 0, sizeof(r));
        r.fbzMode = GHSR_FBZ_ENRECTCLIP | GHSR_FBZ_ENDEPTHBUFFER | (3u << GHSR_FBZ_ZFUNC_SHIFT) |
                    GHSR_FBZ_ZAWRMASK;
        r.renderMode = (it & 1) ? GHSR_RM_32BPP : 0;
        r.clipLeftRight = (unsigned)W;
        r.clipBottomTop = (unsigned)Hgt;
        r.zOffset = 8; r.zEnabled = 1; r.pixelSample = 1; r.sliCount = 1;
        r.windowCoords = 1; r.auxBuffer = 1;
        ghsr_classify(&h, &r);
        zb = h.zMax * frange(0.01, 0.6);
        span = h.zMax * (irand(3) == 0 ? frange(0, 0.3) : frange(0, 0.01));
        for (i = 0; i < 3; i++) {
            v[i][0] = (float)frange(-64, W + 64);
            v[i][1] = (float)frange(-64, Hgt + 64);
            v[i][2] = (float)(zb + frange(0, span));
            v[i][3] = 0.0f;
        }
        if (irand(3) == 0) {                        /* long, thin, obtuse */
            double cx = frange(0, W), cy = frange(0, Hgt), a = frange(0, 6.283);
            double L = frange(200, 1100), w = frange(33, 80);
            v[0][0] = (float)(cx - L * cos(a)); v[0][1] = (float)(cy - L * sin(a));
            v[1][0] = (float)(cx + L * cos(a)); v[1][1] = (float)(cy + L * sin(a));
            v[2][0] = (float)(cx + frange(-1, 1) * L * cos(a) - w * sin(a));
            v[2][1] = (float)(cy + frange(-1, 1) * L * sin(a) + w * cos(a));
        }
        for (i = 0; i < 3; i++) {                   /* inside the guard band */
            if (v[i][0] < -63) v[i][0] = -63;
            if (v[i][0] > W + 63) v[i][0] = (float)(W + 63);
            if (v[i][1] < -63) v[i][1] = -63;
            if (v[i][1] > Hgt + 63) v[i][1] = (float)(Hgt + 63);
        }
        if (!ghsr_load(&h, &t, v[0], v[1], v[2]) || !ghsr_plane(&t)) continue;
        if (ghsr_record_tri(&h, &t) <= 0) continue;
        recs++;
        ext = t.xmax - t.xmin;
        if (t.ymax - t.ymin > ext) ext = t.ymax - t.ymin;
        if (!record_holds(&h, &t, ghsr_err(&h, t.zmax - t.zmin, fabs(t.gx) + fabs(t.gy), ext),
                          AA_STALE_MAX, &tiles))
            bad++;
    }
    printf("        1024x768: %d occluders bounded %d tiles, every tile checked at +-%.4f px x 64 "
           "snaps: %d bad\n", recs, tiles, AA_STALE_MAX, bad);
    CHECK_EQ_I(bad, 0);
    CHECK(recs > 300 && tiles > 20000, "the check saw many recorded tiles");
}

/* Random scenes with a stale aaCtrl on four SLI chips - Glide's rows 7-12, or
 * any 3.4 offsets up to 14/16 px - at every level */
TEST(stale_aactrl_random_scenes_never_drop_a_visible_primitive)
{
    run_opts o = { GHSR_JIT, GHSR_SNAP, 0, 0, -1, 1 };
    run_opts o3 = { GHSR_JIT, GHSR_SNAP, 0, 0, 1, 1 };    /* watertight, for pairs (M6) */
    static const int level[3] = { 2, 1, 3 }, n[3] = { 1200, 600, 800 };
    static const unsigned long long seed[3] = { 0x5ca1ab1e0ddba115ull, 0x1dea5c0ffee00b1eull,
                                                0xbadd0c5eed5eed01ull };
    int i;

    for (i = 0; i < 3; i++) {
        T.quiet = 0;
        run_scenes(n[i], i == 2 ? &o3 : &o, level[i], seed[i]);
        printf("        stale aaCtrl, four chips, level %d: %lld primitives, %lld dropped, "
               "%lld violations, %lld invariant breaches\n",
               level[i], T.prims, T.drops, T.violations, T.invBreaches);
        CHECK_EQ_I(T.violations, 0);
        CHECK_EQ_I(T.invBreaches, 0);
        CHECK_EQ_I(T.offStateDrops, 0);
        CHECK(T.drops > (level[i] == 1 ? 20 : 100), "hidden primitives are still dropped");
    }
}

MUNIT_MAIN("h5 Glide FX_GLIDE_HSR hidden-geometry culler (" GHSR_FROM ")", {
    RUN(level0_does_nothing);
    RUN(the_error_model_constants_are_the_models);
    RUN(sample_ranges_are_conservative_at_integer_edges);
    RUN(drops_triangles_behind_a_full_screen_occluder_both_origins_both_depths);
    RUN(level3_pairs_bound_the_diagonal);
    RUN(drops_a_hidden_quad_fan_and_names_its_tail);
    RUN(level1_tests_only_large_primitives);
    RUN(only_less_and_lequal_plain_z_cull_and_bad_states_empty_the_grid);
    RUN(a_culled_triangle_is_never_an_occluder);
    RUN(random_scenes_never_drop_a_visible_primitive_level2);
    RUN(random_scenes_never_drop_a_visible_primitive_level1);
    RUN(random_scenes_never_drop_a_visible_primitive_level3_pairs);
    RUN(stale_aactrl_rows_match_the_traces_and_fit_the_tolerance);
    RUN(stale_aactrl_the_reviews_occludee_is_kept);
    RUN(stale_aactrl_screen_edge_occluder_bounds_no_border_tile);
    RUN(stale_aactrl_every_recorded_tile_holds_at_every_offset);
    RUN(stale_aactrl_random_scenes_never_drop_a_visible_primitive);
    RUN(checker_catches_a_model_past_the_jitter_tolerance);
    RUN(checker_catches_a_stale_aactrl_past_the_tolerance);
    RUN(checker_catches_a_model_past_the_snap);
    RUN(checker_catches_a_culler_without_its_error_margin);
    RUN(checker_catches_a_missing_clear_reset);
    RUN(checker_catches_pairs_on_a_chip_that_is_not_watertight);
})
