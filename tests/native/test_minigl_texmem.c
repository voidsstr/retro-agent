/* test_minigl_texmem.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/texmem.c: one TMU's
 * texture memory, its frame stamps and its LRU eviction (WP6 of
 * voodoo-cleanroom/docs/v2-minigl-plan.md section 4.9, clean-room lane, 2026-12-22).
 *
 * Glide refuses a download whose start is not 8-byte aligned or whose mipmap spans the
 * 0x200000 boundary, and a TMU reads a texture while the triangles queued before a download
 * are still being drawn. Asserted, each against the value the bug would give:
 *   - alignment: with the memory starting at 4 the first block is at 8 (not 4), a 10-byte
 *     block takes 16 and the next starts at 24 (not 14);
 *   - the split: a block that would cross 0x200000 goes to 0x200000 (not to the free space
 *     below it, where it would cross), and a smaller one then fills the space below;
 *   - eviction order: the least recently used place goes first - a block touched in a later
 *     frame survives although it was allocated first (FIFO would evict it), a window takes
 *     the two oldest neighbours and leaves the newer ones, and of equal ages the place with
 *     the fewest occupants, then the lowest address, is taken;
 *   - only what is in the way is evicted: free space is used before anything is evicted,
 *     and an allocation that cannot succeed evicts nothing (an "evict until it fits" loop
 *     would have emptied the memory first);
 *   - nothing used in the current frame is evicted, and a texture overwritten between two
 *     draws gets a NEW block in the same frame while the old one is RETIRED - its space
 *     comes back at mgl_tm_frame, not before (immediate reuse would hand the pending
 *     triangles' texels to the next texture); with t->reuse = 1 (Q19 lifted) it comes back
 *     at once;
 *   - an evicted block's owner word is zeroed, but not when the owner already put a newer
 *     block's handle there;
 *   - when all 2048 slots are taken the least recently used block is evicted for a slot;
 *   - and 30000 random allocations, touches, releases and frames keep every invariant:
 *     aligned, inside [base, top), not across the split, no overlap, blocks in address
 *     order, the byte count, every owner word naming its own live block, no block used in
 *     the current frame moved or evicted.
 * Then the same rules through src/tex.c, the GL entry points, with fake Glide calls that
 * record what reaches the TMU:
 *   - a texture specified again between two draws in one frame is sent to a NEW address
 *     that does not overlap the first (in-place would overwrite texels the first draw may
 *     still read), the old block is retired, and in the next frame it goes back in place;
 *   - glTexSubImage2D sends the rectangle's whole rows to the resident copy at once, before
 *     any later draw (a deferred update would send nothing until the next draw), and only
 *     to the shadow when the copy is stale or absent;
 *   - a whole mip chain is sent level by level with Glide's LODs and row counts, a filter
 *     change resends nothing and *_MIPMAP_LINEAR never turns the LOD blend on; a broken
 *     chain under a mipmap filter draws untextured, under GL_LINEAR it sends level 0 alone;
 *   - sizes over 256, 16:1, not a power of two, a border, a type other than
 *     GL_UNSIGNED_BYTE and index data into an RGB texture are refused and change nothing;
 *   - the shared palette is sent once per change, a texture's own palette only while
 *     GL_SHARED_TEXTURE_PALETTE_EXT is off;
 *   - glDeleteTextures on a texture drawn in this frame puts its unit back on texture 0 and
 *     retires its block; unit 1 draws through TMU 1, and not at all on a one-TMU board;
 *   - across frames the least recently drawn texture is evicted and sent again when next
 *     drawn, and a frame whose textures fill the TMU draws the next one untextured rather
 *     than evict one it has drawn;
 *   - the coordinate scale is Glide's 256-based range of the aspect (256 x 32 for 8:1).
 */
#include <string.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"
#include "../../voodoo-cleanroom/minigl/src/texmem.c"
#include "../../voodoo-cleanroom/minigl/src/texconv.c"
#include "../../voodoo-cleanroom/minigl/src/tex.c"

static MglTmu tm;
#define K16 0x4000u
#define K32 0x8000u

static FxU32 A(FxU32 h) { return mgl_tm_addr(&tm, h); }

TEST(alignment)
{
    FxU32 r1 = 0, r2 = 0, h1, h2;
    mgl_tm_init(&tm, 4, 0x400000);
    CHECK_EQ_U(tm.base, 8);
    h1 = mgl_tm_alloc(&tm, 10, &r1);
    h2 = mgl_tm_alloc(&tm, 1, &r2);
    CHECK(h1 && h2, "both fit");
    CHECK_EQ_U(r1, h1);
    CHECK_EQ_U(r2, h2);
    CHECK_EQ_U(A(h1), 8);
    CHECK(A(h1) != 4, "not the unaligned base");
    CHECK_EQ_U(mgl_tm_blk(&tm, h1)->size, 16);
    CHECK_EQ_U(A(h2), 24);
    CHECK(A(h2) != 14, "the next start is aligned too");
    CHECK_EQ_U(tm.used, 24);
    mgl_tm_init(&tm, 0, 0x400003);
    CHECK_EQ_U(tm.top, 0x400000);
    CHECK_EQ_U(mgl_tm_alloc(&tm, 0, &r1), 0);                    /* nothing to place */
    CHECK_EQ_U(mgl_tm_alloc(&tm, MGL_TM_SPLIT + 8, &r1), 0);     /* would cross the split */
}

TEST(the_2mb_split)
{
    FxU32 ra = 0, rb = 0, rc = 0, ha, hb, hc;
    mgl_tm_init(&tm, 0, 0x400000);
    ha = mgl_tm_alloc(&tm, 0x1F0000, &ra);
    hb = mgl_tm_alloc(&tm, 0x20000, &rb);    /* 0x1F0000 + 0x20000 would cross 0x200000 */
    hc = mgl_tm_alloc(&tm, 0x8000, &rc);     /* fits below the split */
    CHECK(ha && hb && hc, "all three fit");
    CHECK_EQ_U(A(ha), 0);
    CHECK_EQ_U(A(hb), MGL_TM_SPLIT);
    CHECK(A(hb) != 0x1F0000, "not across the split");
    CHECK_EQ_U(A(hc), 0x1F0000);
    /* a block exactly up to the split is fine */
    mgl_tm_init(&tm, 0, 0x400000);
    ha = mgl_tm_alloc(&tm, 0x1F0000, &ra);
    hb = mgl_tm_alloc(&tm, 0x10000, &rb);
    CHECK_EQ_U(A(hb), 0x1F0000);
    CHECK_EQ_U(A(hb) + mgl_tm_blk(&tm, hb)->size, MGL_TM_SPLIT);
    /* memory that starts above the split, and memory that ends below it */
    mgl_tm_init(&tm, 0x300000, 0x400000);
    ha = mgl_tm_alloc(&tm, 0x20000, &ra);
    CHECK_EQ_U(A(ha), 0x300000);
    mgl_tm_init(&tm, 0, 0x100000);
    ha = mgl_tm_alloc(&tm, 0x100000, &ra);
    CHECK_EQ_U(A(ha), 0);
    CHECK_EQ_U(mgl_tm_alloc(&tm, 8, &rb), 0);  /* full, and everything is in use this frame */
}

/* four 16 KB blocks in 64 KB, allocated in frames 1..4 */
static FxU32 rq[4], hq[4];
static void four(void)
{
    int i;
    mgl_tm_init(&tm, 0, 0x10000);
    for (i = 0; i < 4; i++) {
        hq[i] = mgl_tm_alloc(&tm, K16, &rq[i]);
        mgl_tm_frame(&tm);
    }
}

TEST(eviction_is_lru_by_frame)
{
    FxU32 re = 0, rf = 0, rg = 0, he, hf, hg;
    four();                                   /* frame 5: stamps 1, 2, 3, 4 */
    CHECK_EQ_U(tm.frame, 5);
    mgl_tm_touch(&tm, hq[0]);                 /* block 0 drawn in frame 5 */
    mgl_tm_frame(&tm);                        /* frame 6 */
    he = mgl_tm_alloc(&tm, K16, &re);
    CHECK(he != 0, "fits by evicting");
    CHECK_EQ_I(tm.last_evicts, 1);
    CHECK_EQ_U(rq[1], 0);                     /* stamp 2: the least recently used */
    CHECK(rq[0] != 0, "the block touched in frame 5 survives (FIFO would evict it)");
    CHECK(rq[2] != 0 && rq[3] != 0, "the newer ones stay");
    CHECK_EQ_U(A(he), K16);
    hf = mgl_tm_alloc(&tm, K16, &rf);         /* next oldest: block 2 (stamp 3) */
    CHECK_EQ_U(rq[2], 0);
    CHECK_EQ_U(A(hf), 2 * K16);
    CHECK(rq[0] != 0 && rq[3] != 0, "blocks 0 and 3 stay");
    /* 32 KB now: every window holds a block used in this frame - refused, nothing evicted */
    hg = mgl_tm_alloc(&tm, K32, &rg);
    CHECK_EQ_U(hg, 0);
    CHECK_EQ_U(rg, 0);
    CHECK_EQ_I(tm.last_evicts, 0);
    CHECK(rq[0] != 0 && rq[3] != 0, "a failed allocation evicts nothing");
    CHECK_EQ_U(tm.evicts, 2);
    CHECK_EQ_U(mgl_stats.tex_evicts, 2);
}

TEST(only_what_is_in_the_way)
{
    FxU32 r = 0, h;
    /* free space first: two blocks and 32 KB free - nothing evicted */
    mgl_tm_init(&tm, 0, 0x10000);
    hq[0] = mgl_tm_alloc(&tm, K16, &rq[0]);
    mgl_tm_frame(&tm);
    hq[1] = mgl_tm_alloc(&tm, K16, &rq[1]);
    mgl_tm_frame(&tm);
    h = mgl_tm_alloc(&tm, K32, &r);
    CHECK_EQ_U(A(h), K32);
    CHECK_EQ_I(tm.last_evicts, 0);
    CHECK(rq[0] != 0 && rq[1] != 0, "free space before eviction");
    /* full, stamps 1..4: 32 KB takes the two oldest neighbours, not the newest pair */
    four();
    h = mgl_tm_alloc(&tm, K32, &r);
    CHECK_EQ_U(A(h), 0);
    CHECK_EQ_I(tm.last_evicts, 2);
    CHECK(rq[0] == 0 && rq[1] == 0, "blocks 0 and 1 (stamps 1 and 2) go");
    CHECK(rq[2] != 0 && rq[3] != 0, "blocks 2 and 3 stay");
    /* equal ages: the fewest occupants, then the lowest address */
    mgl_tm_init(&tm, 0, 0x10000);
    hq[0] = mgl_tm_alloc(&tm, 0x2000, &rq[0]);   /* [0, 8K) */
    hq[1] = mgl_tm_alloc(&tm, 0x2000, &rq[1]);   /* [8K, 16K) */
    hq[2] = mgl_tm_alloc(&tm, K16, &rq[2]);      /* [16K, 32K) */
    hq[3] = mgl_tm_alloc(&tm, K32, &rq[3]);      /* [32K, 64K) */
    mgl_tm_frame(&tm);
    h = mgl_tm_alloc(&tm, K16, &r);
    CHECK_EQ_U(A(h), K16);                       /* one occupant, not the two at 0 */
    CHECK_EQ_I(tm.last_evicts, 1);
    CHECK(rq[0] != 0 && rq[1] != 0 && rq[3] != 0, "the others stay");
    CHECK_EQ_U(rq[2], 0);
}

TEST(a_texture_overwritten_between_two_draws)
{
    FxU32 w = 0, ry = 0, old, hy, h1, h2;
    mgl_tm_init(&tm, 0, K32);
    h1 = mgl_tm_alloc(&tm, K16, &w);          /* frame 1: texture X's copy, drawn */
    mgl_tm_touch(&tm, h1);
    /* X is specified again before the next draw: tex.c takes a new block, then releases
       the old one while the queued triangles may still read it */
    old = w;
    h2 = mgl_tm_alloc(&tm, K16, &w);
    CHECK(h2 != 0, "the new copy fits");
    CHECK_EQ_U(w, h2);
    mgl_tm_release(&tm, old);
    CHECK_EQ_U(w, h2);                        /* the old block's release leaves the new handle */
    CHECK(w != 0, "releasing the old block must not zero the owner's new handle");
    CHECK(A(h2) + K16 <= A(h1) || A(h1) + K16 <= A(h2), "the two copies do not overlap");
    CHECK_EQ_I(mgl_tm_blk(&tm, h1)->state, MGL_TM_RETIRED);
    CHECK_EQ_U(tm.used, K32);                 /* the retired space is still held */
    /* another 16 KB in the same frame: the retired space does not come back yet */
    hy = mgl_tm_alloc(&tm, K16, &ry);
    CHECK_EQ_U(hy, 0);
    CHECK(hy == 0 || A(hy) != A(h1), "immediate reuse would overwrite texels still in use");
    mgl_tm_frame(&tm);                        /* frame 2: the retired block is freed */
    CHECK_EQ_I(mgl_tm_blk(&tm, h1)->state, MGL_TM_FREE);
    CHECK_EQ_U(tm.used, K16);
    hy = mgl_tm_alloc(&tm, K16, &ry);
    CHECK(hy != 0, "the space is back at the next frame");
    CHECK_EQ_U(A(hy), A(h1));                 /* where X's old copy was */
    CHECK_EQ_I(tm.last_evicts, 0);
    CHECK(w == h2, "X's new copy untouched");
    /* a block not used in this frame is freed at once */
    mgl_tm_frame(&tm);
    mgl_tm_release(&tm, h2);
    CHECK_EQ_U(w, 0);
    CHECK_EQ_I(mgl_tm_blk(&tm, h2)->state, MGL_TM_FREE);
    CHECK_EQ_U(tm.used, K16);
    /* with Q19 lifted (t->reuse = 1) a block used in this frame is freed at once too */
    mgl_tm_init(&tm, 0, K32);
    tm.reuse = 1;
    h1 = mgl_tm_alloc(&tm, K16, &w);
    old = w;
    h2 = mgl_tm_alloc(&tm, K16, &w);
    mgl_tm_release(&tm, old);
    CHECK_EQ_I(mgl_tm_blk(&tm, h1)->state, MGL_TM_FREE);
    hy = mgl_tm_alloc(&tm, K16, &ry);
    CHECK_EQ_U(A(hy), A(h1));
    CHECK_EQ_U(MGL_TM_REUSE_MIDFRAME, 0);     /* the default stays deferred (Q19) */
}

TEST(owner_words)
{
    FxU32 w1 = 0, w2 = 0, h1, h2, r = 0;
    mgl_tm_init(&tm, 0, K16);
    h1 = mgl_tm_alloc(&tm, K16, &w1);
    CHECK_EQ_U(w1, h1);
    mgl_tm_frame(&tm);
    h2 = mgl_tm_alloc(&tm, K16, &w2);         /* evicts h1 */
    CHECK_EQ_U(w1, 0);
    CHECK_EQ_U(w2, h2);
    /* a failed allocation leaves the word alone */
    r = 77;
    CHECK_EQ_U(mgl_tm_alloc(&tm, K16, &r), 0);
    CHECK_EQ_U(r, 77);
    /* a release twice, or of handle 0, changes nothing */
    mgl_tm_frame(&tm);
    mgl_tm_release(&tm, h2);
    mgl_tm_release(&tm, h2);
    mgl_tm_release(&tm, 0);
    CHECK_EQ_U(tm.used, 0);
    CHECK_EQ_I(tm.n, 0);
    CHECK_EQ_I(tm.nfree, MGL_TM_SLOTS);
}

static FxU32 slotw[MGL_TM_SLOTS + 1];

TEST(slots_run_out)
{
    int i, ok = 1;
    FxU32 h;
    mgl_tm_init(&tm, 0, 0x400000);
    for (i = 0; i < MGL_TM_SLOTS; i++)
        ok &= mgl_tm_alloc(&tm, 8, &slotw[i]) != 0;
    CHECK(ok, "2048 blocks fit");
    CHECK_EQ_I(tm.nfree, 0);
    h = mgl_tm_alloc(&tm, 8, &slotw[MGL_TM_SLOTS]);
    CHECK_EQ_U(h, 0);                         /* every block used in this frame */
    mgl_tm_frame(&tm);
    mgl_tm_touch(&tm, slotw[0]);
    h = mgl_tm_alloc(&tm, 8, &slotw[MGL_TM_SLOTS]);
    CHECK(h != 0, "a slot is freed by eviction");
    CHECK_EQ_I(tm.last_evicts, 1);
    CHECK(slotw[0] != 0, "the touched block keeps its slot");
    CHECK_EQ_U(slotw[1], 0);                  /* the oldest, lowest untouched one */
    CHECK_EQ_U(A(h), 8);                      /* and its space */
}

/* ---- random operations, every invariant after each ------------------------------------- */
#define OWN 600
static FxU32 own[OWN];
static FxU32 rng = 12345;
static FxU32 rnd(FxU32 n)
{
    rng = rng * 1103515245u + 12345u;
    return (rng >> 8) % n;
}

static int check_all(const char **why)
{
    int i;
    FxU32 sum = 0;
    if (tm.n + tm.nfree != MGL_TM_SLOTS) { *why = "slot count"; return 0; }
    for (i = 0; i < tm.n; i++) {
        const MglTmBlk *b = &tm.blk[tm.order[i]];
        if (b->state != MGL_TM_LIVE && b->state != MGL_TM_RETIRED) { *why = "state"; return 0; }
        if ((b->addr & 7u) || (b->size & 7u) || !b->size) { *why = "alignment"; return 0; }
        if (b->addr < tm.base || b->addr + b->size > tm.top) { *why = "bounds"; return 0; }
        if (b->addr < MGL_TM_SPLIT && b->addr + b->size > MGL_TM_SPLIT) { *why = "split"; return 0; }
        if (i + 1 < tm.n && b->addr + b->size > tm.blk[tm.order[i + 1]].addr) { *why = "overlap"; return 0; }
        if (b->state == MGL_TM_LIVE && b->ref && *b->ref != (FxU32)tm.order[i] + 1u) { *why = "ref"; return 0; }
        if (b->state == MGL_TM_RETIRED && b->ref) { *why = "retired ref"; return 0; }
        sum += b->size;
    }
    if (sum != tm.used) { *why = "used"; return 0; }
    for (i = 0; i < OWN; i++)
        if (own[i]) {
            const MglTmBlk *b = &tm.blk[own[i] - 1];
            if (b->state != MGL_TM_LIVE || b->ref != &own[i]) { *why = "owner"; return 0; }
        }
    return 1;
}

TEST(random_operations_keep_every_invariant)
{
    static FxU32 busy_h[OWN], busy_a[OWN];
    int step, nbusy = 0, bad = 0, allocs = 0, fails = 0;
    const char *why = "";
    memset(own, 0, sizeof own);
    mgl_tm_init(&tm, 0x10, 0x240000);         /* 2.25 MB: the split inside, and pressure */
    for (step = 0; step < 30000 && !bad; step++) {
        FxU32 op = rnd(100), o = rnd(OWN);
        int i;
        if (op < 50) {
            static const FxU32 sizes[] = { 8, 64, 0x2AB8, 0x5558, 0xAAB0, 0x15558, 0x2AAB0 };
            FxU32 sz = sizes[rnd(7)];
            FxU32 old = own[o];
            /* what is busy now must not move or go */
            nbusy = 0;
            for (i = 0; i < OWN; i++)
                if (own[i] && mgl_tm_busy(&tm, own[i])) {
                    busy_h[nbusy] = own[i];
                    busy_a[nbusy++] = A(own[i]);
                }
            if (mgl_tm_alloc(&tm, sz, &own[o]))
                allocs++;
            else
                fails++;
            if (old && own[o] != old)
                mgl_tm_release(&tm, old);
            for (i = 0; i < nbusy; i++) {
                const MglTmBlk *b = &tm.blk[busy_h[i] - 1];
                if (busy_h[i] == old)
                    continue;
                if (b->state != MGL_TM_LIVE || b->addr != busy_a[i]) {
                    why = "a block used in this frame was evicted";
                    bad = 1;
                }
            }
        } else if (op < 75) {
            if (own[o])
                mgl_tm_touch(&tm, own[o]);
        } else if (op < 97) {
            if (own[o])
                mgl_tm_release(&tm, own[o]);
            own[o] = 0;
        } else {
            mgl_tm_frame(&tm);
        }
        if (!bad && !check_all(&why))
            bad = 1;
    }
    if (bad)
        fprintf(stderr, "    step %d: %s\n", step, why);
    CHECK(!bad, "every invariant after every operation");
    printf("    %d allocations, %d refused, %u evictions, %u frames\n", allocs, fails, (unsigned)tm.evicts, (unsigned)tm.frame);
    CHECK(allocs > 1000 && fails > 0 && tm.evicts > 100, "the run exercised eviction and refusal");
}

/* ==== tex.c through fake Glide calls ======================================================== */
MglCtx *mgl_cur;                /* dll.c's, in the DLL */
static MglCtx ctx;

enum { G_DL = 1, G_TABLE, G_SOURCE, G_FILTER, G_CLAMP, G_MIP };
typedef struct GrCall {
    int   fn;
    FxI32 tmu;
    FxU32 addr;                 /* download start, source start */
    FxI32 a, b, c, d;           /* DL: this_lod, large_lod, aspect, format; SOURCE: small,
                                   large, aspect, format; FILTER/CLAMP/MIP: the two modes */
    int   r0, r1;               /* DL: first and last row */
    FxU32 word0;                /* DL: the first two bytes of the first row; TABLE: entry 1 */
} GrCall;
static GrCall calls[1024];
static int ncalls;

static GrCall *rec(int fn, FxI32 tmu)
{
    static GrCall junk;
    GrCall *g = ncalls < 1024 ? &calls[ncalls++] : &junk;
    memset(g, 0, sizeof *g);
    g->fn = fn;
    g->tmu = tmu;
    return g;
}

static int count(int fn)
{
    int i, n = 0;
    for (i = 0; i < ncalls; i++)
        n += calls[i].fn == fn;
    return n;
}

static const GrCall *last(int fn)
{
    int i;
    for (i = ncalls - 1; i >= 0; i--)
        if (calls[i].fn == fn)
            return &calls[i];
    return NULL;
}

/* level dims of a Glide LOD in an aspect, as the TMU lays them out */
static void lod_dims(FxI32 lod, FxI32 aspect, int *w, int *h)
{
    int side = 256 >> lod, d = GR_ASPECT_1x1 - aspect;     /* log2(w / h) */
    *w = d >= 0 ? side : side >> -d;
    *h = d >= 0 ? side >> d : side;
    if (*w < 1) *w = 1;
    if (*h < 1) *h = 1;
}

FxU32 grTexMinAddress(FxI32 tmu) { (void)tmu; return 0; }
FxU32 grTexTextureMemRequired(FxU32 even_odd, GrTexInfo *info)
{
    FxI32 l;
    FxU32 n = 0;
    (void)even_odd;
    for (l = info->largeLod; l <= info->smallLod; l++) {
        int w, h;
        lod_dims(l, info->aspectRatio, &w, &h);
        n += (FxU32)(w * h * (info->format >= GR_TEXFMT_16BIT ? 2 : 1));
    }
    return (n + 7u) & ~7u;
}
void grTexDownloadMipMapLevelPartial(FxI32 tmu, FxU32 start, FxI32 this_lod, FxI32 large_lod,
                                     FxI32 aspect, FxI32 format, FxU32 even_odd, void *data,
                                     int first_row, int last_row)
{
    GrCall *g = rec(G_DL, tmu);
    (void)even_odd;
    g->addr = start;
    g->a = this_lod; g->b = large_lod; g->c = aspect; g->d = format;
    g->r0 = first_row; g->r1 = last_row;
    g->word0 = ((const FxU8 *)data)[0] | (FxU32)((const FxU8 *)data)[1] << 8;
}
void grTexDownloadTable(FxI32 tmu, FxU32 table_type, void *data)
{
    GrCall *g = rec(G_TABLE, tmu);
    g->a = (FxI32)table_type;
    g->word0 = ((const FxU32 *)data)[1];
}
void grTexSource(FxI32 tmu, FxU32 start, FxU32 even_odd, GrTexInfo *info)
{
    GrCall *g = rec(G_SOURCE, tmu);
    (void)even_odd;
    g->addr = start;
    g->a = info->smallLod; g->b = info->largeLod; g->c = info->aspectRatio; g->d = info->format;
}
void grTexFilterMode(FxI32 tmu, FxI32 min_filter, FxI32 mag_filter)
{
    GrCall *g = rec(G_FILTER, tmu);
    g->a = min_filter; g->b = mag_filter;
}
void grTexClampMode(FxI32 tmu, FxI32 s_mode, FxI32 t_mode)
{
    GrCall *g = rec(G_CLAMP, tmu);
    g->a = s_mode; g->b = t_mode;
}
void grTexMipMapMode(FxI32 tmu, FxI32 mode, FxBool lod_blend)
{
    GrCall *g = rec(G_MIP, tmu);
    g->a = mode; g->b = lod_blend;
}

static FxU8 pix[256 * 256 * 4];

static void ctx_open(int ntmu, int ram_mb)
{
    if (mgl_cur)
        mgl_tex_shutdown(&ctx);
    memset(&ctx, 0, sizeof ctx);
    ctx.vx.prim = MGL_PRIM_NONE;
    ctx.wg.ntmu = ntmu;
    ctx.wg.tmu_ram[0] = ctx.wg.tmu_ram[1] = ram_mb;
    ctx.gl.enables = MGL_EN_SHARED_PALETTE;
    mgl_cur = &ctx;
    mgl_tex_init(&ctx);
    ncalls = 0;
}

static void fill(int v, int bytes)
{
    memset(pix, v, (size_t)bytes);
}

static void linear(void)
{
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)GL_LINEAR);
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLfloat)GL_LINEAR);
}

/* a lightmap page as Quake II makes one: 128x128, internal format 3, RGBA data */
static void lightmap(GLuint name, int v)
{
    glBindTexture(GL_TEXTURE_2D, name);
    linear();
    fill(v, 128 * 128 * 4);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 128, 128, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
}

static int retired(int t)
{
    int i, n = 0;
    for (i = 0; i < tx.tmu[t].n; i++)
        n += tx.tmu[t].blk[tx.tmu[t].order[i]].state == MGL_TM_RETIRED;
    return n;
}

TEST(tex_upload_ready_and_coordinates)
{
    const GrCall *g;
    ctx_open(2, 4);
    glBindTexture(GL_TEXTURE_2D, 1153);
    fill(0x80, 256 * 32 * 4);
    glTexImage2D(GL_TEXTURE_2D, 0, 4, 256, 32, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    linear();
    CHECK_EQ_I(ncalls, 0);                          /* nothing reaches the TMU before a draw */
    CHECK_EQ_I(ctx.tx.unit[0].bound, 1153);
    CHECK_EQ_U(ctx.tx.unit[0].base, GL_RGBA);
    CHECK_EQ_I(ctx.tx.unit[0].complete, 1);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(ctx.tx.unit[0].ready, 1);
    CHECK_EQ_I(count(G_DL), 1);
    g = last(G_DL);
    CHECK(g && g->tmu == 0 && g->a == GR_LOD_256 && g->b == GR_LOD_256, "level 0 at LOD 256");
    CHECK(g && g->c == GR_ASPECT_8x1 && g->d == GR_TEXFMT_ARGB_4444, "8x1, ARGB_4444");
    CHECK(g && g->r0 == 0 && g->r1 == 31, "rows 0..31");
    CHECK(g && g->word0 == 0x8888, "the texels, converted");
    g = last(G_SOURCE);
    CHECK(g && g->a == GR_LOD_256 && g->b == GR_LOD_256 && g->c == GR_ASPECT_8x1, "source");
    g = last(G_FILTER);
    CHECK(g && g->a == GR_TEXTUREFILTER_BILINEAR && g->b == GR_TEXTUREFILTER_BILINEAR, "filters");
    g = last(G_CLAMP);
    CHECK(g && g->a == GR_TEXTURECLAMP_WRAP && g->b == GR_TEXTURECLAMP_WRAP, "GL_REPEAT is wrap");
    g = last(G_MIP);
    CHECK(g && g->a == GR_MIPMAP_DISABLE && g->b == FXFALSE, "no mipmapping");
    CHECK(ctx.xf.ts[0][0] == 256.0f && ctx.xf.ts[0][1] == 32.0f, "ts 256 x 32");
    CHECK(ctx.xf.ts[0][1] != 256.0f, "not a square range");
    ncalls = 0;
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);          /* nothing changed: a check and a stamp */
    CHECK_EQ_I(ncalls, 0);
    /* GL_CLAMP reaches the TMU as clamp, and nothing is resent for it */
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, (GLfloat)GL_CLAMP);
    CHECK_EQ_I(ctx.tx.unit[0].ready, 0);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_DL), 0);
    g = last(G_CLAMP);
    CHECK(g && g->a == GR_TEXTURECLAMP_CLAMP && g->b == GR_TEXTURECLAMP_WRAP, "s clamped");
    CHECK_EQ_I(ncalls, 1);
}

TEST(tex_mip_chain_whole_or_level0)
{
    static const int hs[7] = { 16, 8, 4, 2, 1, 1, 1 };
    int l, ok = 1;
    const GrCall *g;
    ctx_open(2, 4);
    glBindTexture(GL_TEXTURE_2D, 1200);
    for (l = 0; l < 7; l++) {
        int w = 64 >> l, h = hs[l];
        if (w < 1) w = 1;
        fill(l, w * h * 4);
        glTexImage2D(GL_TEXTURE_2D, l, 3, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    }
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)GL_LINEAR_MIPMAP_NEAREST);
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLfloat)GL_LINEAR);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_DL), 7);
    for (l = 0; l < 7; l++) {
        const GrCall *d = &calls[l];
        ok &= d->fn == G_DL && d->a == GR_LOD_64 + l && d->b == GR_LOD_64 &&
              d->c == GR_ASPECT_4x1 && d->r0 == 0 && d->r1 == hs[l] - 1;
    }
    CHECK(ok, "levels 64x16 .. 1x1 at LODs 64 .. 1, each with its own rows");
    g = last(G_SOURCE);
    CHECK(g && g->a == GR_LOD_1 && g->b == GR_LOD_64, "the whole chain in the source");
    g = last(G_MIP);
    CHECK(g && g->a == GR_MIPMAP_NEAREST && g->b == FXFALSE, "nearest mipmapping");
    /* *_MIPMAP_LINEAR: the same modes (no LOD blend), nothing resent */
    ncalls = 0;
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)GL_LINEAR_MIPMAP_LINEAR);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(ncalls, 0);
    CHECK(!last(G_MIP) || last(G_MIP)->b == FXFALSE, "never a trilinear blend");
    /* a filter without mipmaps: modes only, no texels */
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)GL_NEAREST);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_DL), 0);
    g = last(G_FILTER);
    CHECK(g && g->a == GR_TEXTUREFILTER_POINT_SAMPLED && g->b == GR_TEXTUREFILTER_BILINEAR, "nearest min");
    g = last(G_MIP);
    CHECK(g && g->a == GR_MIPMAP_DISABLE, "mipmapping off");
    /* level 3 at the wrong size: the chain is broken */
    fill(9, 4 * 4 * 4);
    glTexImage2D(GL_TEXTURE_2D, 3, 3, 4, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)GL_LINEAR_MIPMAP_NEAREST);
    ncalls = 0;
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 0);          /* GL 1.1: untextured */
    CHECK_EQ_I(ctx.tx.unit[0].complete, 0);
    CHECK_EQ_I(ncalls, 0);
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)GL_LINEAR);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_DL), 1);                     /* level 0 alone, in its new layout */
    g = last(G_SOURCE);
    CHECK(g && g->a == GR_LOD_64 && g->b == GR_LOD_64, "level 0 only");
}

/* every GL filter pair on a complete chain: minification from the min filter - GL_NEAREST
   and both GL_NEAREST_MIPMAP_* point sampled, the rest bilinear - magnification from the mag
   filter, and nearest mipmapping (never a LOD blend) for the four *_MIPMAP_* filters. The
   review of 2026-12-22: GL_NEAREST magnification and the GL_NEAREST_MIPMAP_* filters were in
   no test, so "magnification always bilinear" and "GL_NEAREST_MIPMAP_LINEAR bilinear" passed */
TEST(tex_filter_modes)
{
    static const struct { GLenum gl; FxI32 tmu, mip; } mins[6] = {
        { GL_NEAREST, GR_TEXTUREFILTER_POINT_SAMPLED, GR_MIPMAP_DISABLE },
        { GL_LINEAR, GR_TEXTUREFILTER_BILINEAR, GR_MIPMAP_DISABLE },
        { GL_NEAREST_MIPMAP_NEAREST, GR_TEXTUREFILTER_POINT_SAMPLED, GR_MIPMAP_NEAREST },
        { GL_LINEAR_MIPMAP_NEAREST, GR_TEXTUREFILTER_BILINEAR, GR_MIPMAP_NEAREST },
        { GL_NEAREST_MIPMAP_LINEAR, GR_TEXTUREFILTER_POINT_SAMPLED, GR_MIPMAP_NEAREST },
        { GL_LINEAR_MIPMAP_LINEAR, GR_TEXTUREFILTER_BILINEAR, GR_MIPMAP_NEAREST },
    };
    static const struct { GLenum gl; FxI32 tmu; } mags[2] = {
        { GL_NEAREST, GR_TEXTUREFILTER_POINT_SAMPLED },
        { GL_LINEAR, GR_TEXTUREFILTER_BILINEAR },
    };
    int i, j, l, ok = 1, near_mag_bilinear = 0, near_min_bilinear = 0;
    ctx_open(2, 4);
    glBindTexture(GL_TEXTURE_2D, 1600);
    for (l = 0; l < 4; l++) {                       /* 8x8 .. 1x1: complete for every filter */
        fill(l + 1, (8 >> l) * (8 >> l) * 4);
        glTexImage2D(GL_TEXTURE_2D, l, 3, 8 >> l, 8 >> l, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    }
    for (i = 0; i < 6; i++)
        for (j = 0; j < 2; j++) {
            const GrCall *f, *m;
            glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)mins[i].gl);
            glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLfloat)mags[j].gl);
            CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
            f = last(G_FILTER);                     /* only changes are sent: the last call */
            m = last(G_MIP);                        /* is what the TMU holds now */
            if (!f || !m || f->a != mins[i].tmu || f->b != mags[j].tmu || m->a != mins[i].mip ||
                m->b != FXFALSE) {
                printf("    min %04x mag %04x: filter %d,%d mip %d,%d\n", (unsigned)mins[i].gl,
                       (unsigned)mags[j].gl, f ? (int)f->a : -1, f ? (int)f->b : -1,
                       m ? (int)m->a : -1, m ? (int)m->b : -1);
                ok = 0;
            }
            if (f && mags[j].gl == GL_NEAREST && f->b == GR_TEXTUREFILTER_BILINEAR)
                near_mag_bilinear++;
            if (f && mins[i].tmu == GR_TEXTUREFILTER_POINT_SAMPLED &&
                f->a == GR_TEXTUREFILTER_BILINEAR)
                near_min_bilinear++;
        }
    CHECK(ok, "each of the 12 pairs: its two TMU filters and its mip mode");
    CHECK_EQ_I(near_mag_bilinear, 0);               /* "magnification always bilinear": 6 */
    CHECK_EQ_I(near_min_bilinear, 0);               /* a NEAREST* min made bilinear: 2 each */
    CHECK_EQ_I(count(G_FILTER) <= 12, 1);
}

TEST(tex_overwritten_between_two_draws)
{
    FxU32 a1, a2, a3, size = 128 * 128 * 2;
    ctx_open(2, 4);
    lightmap(1024, 0x10);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);          /* draw 1 */
    a1 = last(G_DL)->addr;
    CHECK(last(G_SOURCE) && last(G_SOURCE)->addr == a1, "drawn from a1");
    /* the game specifies it again before the next draw of the same frame */
    fill(0x20, 128 * 128 * 4);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 128, 128, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_I(ctx.tx.unit[0].ready, 0);
    ncalls = 0;
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);          /* draw 2 */
    CHECK_EQ_I(count(G_DL), 1);
    a2 = last(G_DL)->addr;
    CHECK(a2 != a1, "not in place: the first draw may still read a1");
    CHECK(a2 + size <= a1 || a1 + size <= a2, "the two copies do not overlap");
    CHECK(last(G_SOURCE) && last(G_SOURCE)->addr == a2, "draw 2 reads a2");
    CHECK_EQ_I(retired(0), 1);
    /* the next frame: the retired block is free, and a new specification goes in place */
    mgl_tex_frame(&ctx);
    CHECK_EQ_I(retired(0), 0);
    fill(0x30, 128 * 128 * 4);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 128, 128, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    ncalls = 0;
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    a3 = last(G_DL)->addr;
    CHECK_EQ_U(a3, a2);                             /* not drawn in this frame yet: in place */
    CHECK_EQ_I(count(G_SOURCE), 0);                 /* the TMU already reads a2 */
}

TEST(tex_subimage_sent_at_once)
{
    const GrCall *g;
    FxU32 a;
    ctx_open(2, 4);
    lightmap(1025, 0);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    a = last(G_DL)->addr;
    ncalls = 0;
    fill(0xFF, 8 * 3 * 4);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 16, 40, 8, 3, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_I(count(G_DL), 1);                     /* now, before any later draw */
    CHECK(count(G_DL) != 0, "a deferred update would send nothing here");
    g = last(G_DL);
    CHECK(g && g->addr == a && g->a == GR_LOD_128 && g->b == GR_LOD_128, "into the resident copy");
    CHECK(g && g->r0 == 40 && g->r1 == 42, "whole rows 40..42");
    CHECK(g && g->word0 == 0, "data starts at row 40, column 0 (still black)");
    CHECK_EQ_U(((FxU16 *)tx.cur[0]->lv[0])[40 * 128 + 16], 0xFFFF);   /* the shadow */
    CHECK_EQ_U(((FxU16 *)tx.cur[0]->lv[0])[40 * 128 + 15], 0);
    CHECK_EQ_U(((FxU16 *)tx.cur[0]->lv[0])[43 * 128 + 16], 0);
    CHECK_EQ_I(ctx.tx.unit[0].ready, 1);            /* still drawable as it is */
    CHECK_EQ_U(mgl_stats.tex_subs, 1);
    /* a stale copy (specified again, not yet drawn): the shadow only */
    fill(0, 128 * 128 * 4);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 128, 128, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    ncalls = 0;
    fill(0xFF, 4);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_I(ncalls, 0);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK(last(G_DL) && last(G_DL)->word0 == 0xFFFF, "the whole level, with the update");
    /* a texture never drawn: the shadow only */
    lightmap(1026, 0);
    ncalls = 0;
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_I(ncalls, 0);
    /* outside the level, or no image: refused, nothing changes */
    mgl_stats.unsupported = 0;
    glTexSubImage2D(GL_TEXTURE_2D, 0, 120, 0, 16, 1, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    glTexSubImage2D(GL_TEXTURE_2D, 1, 0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_U(mgl_stats.unsupported, 2);
    CHECK_EQ_I(ncalls, 0);
}

TEST(tex_refusals)
{
    ctx_open(2, 4);
    glBindTexture(GL_TEXTURE_2D, 1300);
    fill(1, 64 * 64 * 4);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 64, 64, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    mgl_stats.unsupported = 0;
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 512, 512, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 256, 16, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);   /* 16:1 */
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 96, 64, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 64, 64, 1, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 64, 64, 0, GL_RGBA, GL_FLOAT, pix);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 64, 64, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_2D, 9, 3, 1, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_1D, 0, 3, 64, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_U(mgl_stats.unsupported, 8);
    CHECK_EQ_I(tx.cur[0]->w[0], 64);                /* level 0 untouched */
    CHECK_EQ_U(tx.cur[0]->lf[0].gfmt, GR_TEXFMT_RGB_565);
    /* inside glBegin: glTexImage2D is refused, glTexParameterf is kept for the next one */
    ctx.vx.prim = GL_TRIANGLES;
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 32, 32, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, (GLfloat)GL_CLAMP);
    ctx.vx.prim = MGL_PRIM_NONE;
    CHECK_EQ_U(mgl_stats.unsupported, 9);
    CHECK_EQ_I(tx.cur[0]->w[0], 64);
    CHECK_EQ_U(tx.cur[0]->wrap_t, GL_CLAMP);
    /* a parameter value that is not one of the enums: refused, unchanged */
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, 12345.0f);
    CHECK_EQ_U(mgl_stats.unsupported, 10);
    CHECK_EQ_U(tx.cur[0]->min, GL_NEAREST_MIPMAP_LINEAR);   /* GL 1.1's default */
    glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_PRIORITY, 0.5f);   /* accepted, ignored */
    CHECK_EQ_U(mgl_stats.unsupported, 10);
}

TEST(tex_palettes)
{
    static FxU8 rgb[256 * 3];
    int i;
    ctx_open(2, 4);
    for (i = 0; i < 256 * 3; i++)
        rgb[i] = (FxU8)i;
    glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGB, 256, GL_RGB, GL_UNSIGNED_BYTE, rgb);
    CHECK_EQ_I(ncalls, 0);                          /* sent when a paletted texture is drawn */
    glBindTexture(GL_TEXTURE_2D, 1400);
    fill(7, 64 * 64);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_COLOR_INDEX8_EXT, 64, 64, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    linear();
    CHECK_EQ_U(ctx.tx.unit[0].base, GL_COLOR_INDEX);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_TABLE), 1);
    CHECK(last(G_TABLE) && last(G_TABLE)->a == GR_TEXTABLE_PALETTE &&
          last(G_TABLE)->word0 == 0xFF030405u, "entry 1 = (3, 4, 5), alpha 255");
    CHECK(last(G_DL) && last(G_DL)->d == GR_TEXFMT_P_8 && last(G_DL)->word0 == 0x0707, "P_8 indices");
    ncalls = 0;
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_TABLE), 0);                  /* once per change, not per draw */
    /* the cinematic's palette: sent again at the next draw */
    rgb[3] = 99;
    glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGB, 256, GL_RGB, GL_UNSIGNED_BYTE, rgb);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_TABLE), 1);
    CHECK_EQ_U(last(G_TABLE)->word0, 0xFF630405u);
    CHECK_EQ_I(count(G_DL), 0);                     /* the texels are not resent for it */
    /* its own palette: ignored while the shared palette is on, used when it is off */
    rgb[3] = 200;
    ncalls = 0;
    glColorTableEXT(GL_TEXTURE_2D, GL_RGB, 256, GL_RGB, GL_UNSIGNED_BYTE, rgb);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_TABLE), 0);
    ctx.gl.enables &= ~MGL_EN_SHARED_PALETTE;      /* glDisable(GL_SHARED_TEXTURE_PALETTE_EXT) */
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_TABLE), 1);
    CHECK_EQ_U(last(G_TABLE)->word0, 0xFFC80405u);
    /* gl3DfxSetPaletteEXT takes 0xAARRGGBB as it is */
    {
        static GLuint p[256];
        p[1] = 0x00112233u;
        ctx.gl.enables |= MGL_EN_SHARED_PALETTE;
        gl3DfxSetPaletteEXT(p);
        CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
        CHECK_EQ_U(last(G_TABLE)->word0, 0x00112233u);
    }
    /* an RGB texture sends no palette */
    ncalls = 0;
    lightmap(1027, 1);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_TABLE), 0);
}

/* the log, as the DLL writes it: log.c hands every line to mgl_host_sink on the host */
#define TLINES 64
static char tline[TLINES][256];
static int ntline;
static void tsink(const char *s, int len)
{
    if (ntline < TLINES) {
        if (len > 255)
            len = 255;
        memcpy(tline[ntline], s, (size_t)len);
        tline[ntline][len] = 0;
    }
    ntline++;
}
static int tlines(const char *prefix)
{
    int i, n = 0;
    for (i = 0; i < ntline && i < TLINES; i++)
        n += strncmp(tline[i], prefix, strlen(prefix)) == 0;
    return n;
}

/* Quake II's paletted chain: every level GL_COLOR_INDEX8_EXT, packed tightly, with no
   glPixelStorei. mglx reads the rows 4-byte aligned, as GL 1.1 says (until observed: Q9), so
   a level whose rows are not whole words (the 2x2, the 1x2) is read from other bytes than
   the game wrote - and says so once per context (the review of 2026-12-22) */
TEST(tex_unpack_alignment_is_logged)
{
    static const FxU8 lv2x2[8] = { 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0, 0 };
    const FxU8 *s;
    mgl_host_sink = tsink;
    ntline = 0;
    ctx_open(2, 4);
    glBindTexture(GL_TEXTURE_2D, 1500);
    /* rows of whole words, or a single row: both rules read the same bytes; nothing logged */
    fill(7, 64);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_COLOR_INDEX8_EXT, 4, 4, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_2D, 1, GL_COLOR_INDEX8_EXT, 2, 1, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_2D, 2, 3, 2, 2, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);   /* 8-byte rows */
    CHECK_EQ_I(tlines("tex: glTex"), 0);
    /* the 2x2 level: rows of 2 bytes */
    memcpy(pix, lv2x2, sizeof lv2x2);
    glTexImage2D(GL_TEXTURE_2D, 1, GL_COLOR_INDEX8_EXT, 2, 2, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_I(tlines("tex: glTexImage2D 2x2 of 1-byte texels: rows read 4 bytes apart, as "
                      "GL_UNPACK_ALIGNMENT 4 says, not 2 (until observed: Q9)"), 1);
    s = tx.cur[0]->lv[1];
    CHECK_EQ_U(s[0], 0x11);
    CHECK_EQ_U(s[1], 0x22);
    CHECK_EQ_U(s[2], 0x55);                         /* row 1 from byte 4: GL 1.1's rule */
    CHECK_EQ_U(s[3], 0x66);
    CHECK(s[2] != 0x33 && s[3] != 0x44, "not the tight row: that rule waits on Q9");
    /* once per context: the 1x2 level, the 2x2 again and a sub-image add no line */
    glTexImage2D(GL_TEXTURE_2D, 2, GL_COLOR_INDEX8_EXT, 1, 2, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    glTexImage2D(GL_TEXTURE_2D, 1, GL_COLOR_INDEX8_EXT, 2, 2, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    glTexSubImage2D(GL_TEXTURE_2D, 1, 0, 0, 2, 2, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_I(tlines("tex: glTex"), 1);
    /* a new context says it again; a sub-image names itself */
    ctx_open(2, 4);
    glBindTexture(GL_TEXTURE_2D, 1501);
    fill(7, 64);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_COLOR_INDEX8_EXT, 4, 4, 0, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 1, 1, 2, 3, GL_COLOR_INDEX, GL_UNSIGNED_BYTE, pix);
    CHECK_EQ_I(tlines("tex: glTexSubImage2D 2x3 of 1-byte texels: rows read 4 bytes apart"), 1);
    CHECK_EQ_I(tlines("tex: glTex"), 2);
    mgl_host_sink = 0;
}

TEST(tex_delete_and_units)
{
    FxU32 a1;
    ctx_open(2, 4);
    lightmap(1100, 3);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    a1 = last(G_DL)->addr;
    {
        GLuint n = 1100;
        glDeleteTextures(1, &n);
    }
    CHECK_EQ_I(ctx.tx.unit[0].bound, 0);            /* back on texture 0 */
    CHECK_EQ_I(ctx.tx.unit[0].ready, 0);
    CHECK_EQ_I(retired(0), 1);                      /* drawn in this frame: retired */
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 0);          /* texture 0 has no image */
    lightmap(1101, 4);
    ncalls = 0;
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK(last(G_DL)->addr != a1, "the deleted texture's block is not reused in its frame");
    mgl_tex_frame(&ctx);
    CHECK_EQ_I(retired(0), 0);
    /* unit 1 draws through TMU 1 */
    ctx.unit = 1;
    lightmap(1102, 5);
    ncalls = 0;
    CHECK_EQ_I(mgl_tex_ready(&ctx, 1), 1);
    CHECK(last(G_DL) && last(G_DL)->tmu == 1 && last(G_SOURCE)->tmu == 1, "TMU 1");
    CHECK_EQ_I(ctx.tx.unit[1].tmu, 1);
    ctx.unit = 0;
    /* one TMU: unit 1 draws untextured */
    ctx_open(1, 4);
    CHECK_EQ_I(ctx.tx.unit[1].tmu, -1);
    ctx.unit = 1;
    lightmap(1103, 6);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 1), 0);
    ctx.unit = 0;
    lightmap(1104, 6);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    /* names past the direct table go to the hash and still work */
    glBindTexture(GL_TEXTURE_2D, 70000);
    fill(2, 8 * 8 * 4);
    glTexImage2D(GL_TEXTURE_2D, 0, 3, 8, 8, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
    linear();
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(ctx.tx.unit[0].bound, 70000);
    {
        GLuint n = 70000;
        glDeleteTextures(1, &n);
        CHECK(tx_find(70000, 0) == NULL, "deleted from the hash");
    }
}

TEST(tex_eviction_across_frames)
{
    GLuint i;
    FxU32 first;
    int none;
    ctx_open(2, 1);                                 /* 1 MB: eight 256x256 RGB_565 textures */
    for (i = 0; i < 9; i++) {
        glBindTexture(GL_TEXTURE_2D, 2000 + i);
        fill((int)i, 256 * 256 * 4);
        glTexImage2D(GL_TEXTURE_2D, 0, 3, 256, 256, 0, GL_RGBA, GL_UNSIGNED_BYTE, pix);
        linear();
        CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
        if (i == 0)
            first = last(G_DL)->addr;
        mgl_tex_frame(&ctx);
    }
    CHECK_EQ_U(last(G_DL)->addr, first);            /* the 9th took the least recently drawn */
    CHECK_EQ_U(tx_find(2000, 0)->cp[0].h, 0);       /* evicted */
    CHECK(tx_find(2001, 0)->cp[0].h != 0, "the next oldest stays");
    /* the evicted one is sent again when drawn; one still resident is not */
    glBindTexture(GL_TEXTURE_2D, 2008);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    ncalls = 0;
    glBindTexture(GL_TEXTURE_2D, 2005);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_DL), 0);
    glBindTexture(GL_TEXTURE_2D, 2000);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    CHECK_EQ_I(count(G_DL), 1);
    /* one frame drawing eight textures fills the TMU: the ninth draws untextured, and none
       of the eight drawn in this frame is evicted for it */
    mgl_tex_frame(&ctx);
    for (i = 0; i < 8; i++) {
        glBindTexture(GL_TEXTURE_2D, 2000 + i);
        CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);
    }
    glBindTexture(GL_TEXTURE_2D, 2008);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 0);
    for (none = 0, i = 0; i < 8; i++)
        none += tx_find(2000 + i, 0)->cp[0].h == 0;
    CHECK_EQ_I(none, 0);
    mgl_tex_frame(&ctx);
    CHECK_EQ_I(mgl_tex_ready(&ctx, 0), 1);          /* the next frame it fits again */
    mgl_tex_shutdown(&ctx);
    mgl_cur = NULL;
    CHECK_EQ_U(tx.shadow_now, 0);
}

MUNIT_MAIN("minigl texmem (WP6: TMU memory, LRU, the 2 MB split, tex.c)", {
    RUN(alignment);
    RUN(the_2mb_split);
    RUN(eviction_is_lru_by_frame);
    RUN(only_what_is_in_the_way);
    RUN(a_texture_overwritten_between_two_draws);
    RUN(owner_words);
    RUN(slots_run_out);
    RUN(random_operations_keep_every_invariant);
    RUN(tex_upload_ready_and_coordinates);
    RUN(tex_mip_chain_whole_or_level0);
    RUN(tex_filter_modes);
    RUN(tex_overwritten_between_two_draws);
    RUN(tex_subimage_sent_at_once);
    RUN(tex_refusals);
    RUN(tex_palettes);
    RUN(tex_unpack_alignment_is_logged);
    RUN(tex_delete_and_units);
    RUN(tex_eviction_across_frames);
})
