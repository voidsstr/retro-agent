/* SPDX-License-Identifier: MIT */
/*
 * texmem.c - one TMU's texture memory: blocks, frame stamps and LRU eviction (plan section
 * 4.9). WP6, pure. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * The rules, each one a texmem invariant of tests/native/test_minigl_texmem.c:
 *   - every block starts 8-byte aligned (Glide refuses an unaligned start) and none crosses
 *     MGL_TM_SPLIT, 0x200000: Glide refuses a mipmap that spans the 2 MB boundary;
 *   - a block used in the current frame (stamped by mgl_tm_touch or by its allocation) is
 *     never evicted, and one its owner releases in that frame is RETIRED: its space comes
 *     back at the next frame, not before. A triangle the chip has not drawn yet may still
 *     read it (until observed: Q19; t->reuse = 1 lifts both rules in one place);
 *   - eviction is LRU by frame stamp: of every place the new block could go, the one taken
 *     is the place whose most recently used occupant is the least recently used, then the
 *     one with the fewest occupants, then the lowest address. Only what is in the way is
 *     evicted, and an allocation that cannot succeed evicts nothing;
 *   - an evicted block's owner finds out through the handle word it gave mgl_tm_alloc,
 *     which is zeroed (only while it still holds that block's handle: an owner may already
 *     have put a newer block's handle there), so a nonzero handle always names the owner's
 *     own live block. mgl_tm_alloc writes the word only when it succeeds.
 * No Win32 and no Glide calls: the host test includes this file. The owner (tex.c) takes
 * the sizes from grTexTextureMemRequired and the bounds from grTexMinAddress and the TMU's
 * RAM, and sends the texels itself.
 */
#include "mgl_tex.h"

#define TM_NONE 0xFFFFFFFFu

static FxU32 tm_align(FxU32 a)
{
    return (a + 7u) & ~7u;
}

void mgl_tm_init(MglTmu *t, FxU32 base, FxU32 top)
{
    int i;
    memset(t, 0, sizeof *t);
    t->base = tm_align(base);
    t->top = top & ~7u;
    if (t->top < t->base)
        t->top = t->base;
    t->frame = 1;
    t->reuse = MGL_TM_REUSE_MIDFRAME;
    for (i = 0; i < MGL_TM_SLOTS; i++)
        t->freel[i] = (FxU16)(MGL_TM_SLOTS - 1 - i);    /* slot 0 is popped first */
    t->nfree = MGL_TM_SLOTS;
}

/* order[] index of the block at addr (blocks never share a start) */
static int tm_index(const MglTmu *t, FxU32 addr)
{
    int lo = 0, hi = t->n - 1;
    while (lo <= hi) {
        int mid = (lo + hi) >> 1;
        FxU32 a = t->blk[t->order[mid]].addr;
        if (a == addr)
            return mid;
        if (a < addr)
            lo = mid + 1;
        else
            hi = mid - 1;
    }
    return -1;
}

/* take order[i] out; evicted: tell its owner */
static void tm_free(MglTmu *t, int i, int evicted)
{
    int s = t->order[i];
    MglTmBlk *b = &t->blk[s];
    if (evicted) {
        if (b->ref && *b->ref == (FxU32)s + 1u)
            *b->ref = 0;
        t->evicts++;
        t->last_evicts++;
        mgl_stats.tex_evicts++;
    }
    t->used -= b->size;
    b->state = MGL_TM_FREE;
    b->ref = 0;
    memmove(&t->order[i], &t->order[i + 1], (size_t)(t->n - i - 1) * sizeof t->order[0]);
    t->n--;
    t->freel[t->nfree++] = (FxU16)s;
}

static int tm_evictable(const MglTmu *t, const MglTmBlk *b)
{
    return b->state == MGL_TM_LIVE && (t->reuse || b->stamp != t->frame);
}

/* the best place found so far: start, cost (0 = free space, else the newest occupant's
 * stamp + 1), the occupants' first order[] index and their number */
typedef struct TmBest {
    FxU32 a, cost;
    int   first, n;
} TmBest;

/* the place at a, whose occupants start at order[i]: better than *bp? 1 once it is free */
static int tm_try(MglTmu *t, FxU32 a, int i, FxU32 size, TmBest *bp)
{
    FxU32 e = a + size, cost = 0;
    int k, nb = 0;
    if (e > t->top || e < a || (a < MGL_TM_SPLIT && e > MGL_TM_SPLIT))
        return 0;                   /* past the top, or across the split (its own candidate) */
    for (k = i; k < t->n; k++) {
        const MglTmBlk *b = &t->blk[t->order[k]];
        if (b->addr >= e)
            break;
        if (!tm_evictable(t, b))
            return 0;
        if (b->stamp + 1u > cost)
            cost = b->stamp + 1u;
        nb++;
        if (bp->a != TM_NONE && (cost > bp->cost || (cost == bp->cost && nb > bp->n)))
            return 0;               /* already worse than what we have */
    }
    if (bp->a != TM_NONE && (cost > bp->cost || (cost == bp->cost && nb >= bp->n)))
        return 0;                   /* no better: candidates come in address order */
    bp->a = a;
    bp->cost = cost;
    bp->first = i;
    bp->n = nb;
    return cost == 0;
}

/* The cheapest place for size bytes, *first and *count giving its occupants (order[]
 * indices, all evictable): the least recently used newest occupant, then the fewest
 * occupants, then the lowest address. The candidates are the base, every block's end and
 * the split, visited in address order: any other place slides down to one of them without
 * taking in another block. */
static FxU32 tm_place(MglTmu *t, FxU32 size, int *first, int *count)
{
    TmBest best;
    int c, split = MGL_TM_SPLIT > t->base && MGL_TM_SPLIT < t->top;
    best.a = TM_NONE;
    best.cost = 0;
    best.first = best.n = 0;
    for (c = -1; c < t->n; c++) {
        FxU32 a = c < 0 ? t->base : tm_align(t->blk[t->order[c]].addr + t->blk[t->order[c]].size);
        if (split && a >= MGL_TM_SPLIT) {
            split = 0;
            if (a > MGL_TM_SPLIT) { /* the split itself first: its occupants start after it */
                int i = c + 1;
                while (i > 0 && t->blk[t->order[i - 1]].addr >= MGL_TM_SPLIT)
                    i--;
                if (tm_try(t, MGL_TM_SPLIT, i, size, &best))
                    break;
            }
        }
        if (tm_try(t, a, c + 1, size, &best))
            break;                  /* free space: the lowest such place */
    }
    if (split && (best.a == TM_NONE || best.cost != 0)) {   /* every block ends below it */
        int i = t->n;
        while (i > 0 && t->blk[t->order[i - 1]].addr >= MGL_TM_SPLIT)
            i--;
        tm_try(t, MGL_TM_SPLIT, i, size, &best);
    }
    *first = best.first;
    *count = best.n;
    return best.a;
}

/* the least recently used evictable block, to free a slot */
static int tm_lru(const MglTmu *t)
{
    int i, best = -1;
    for (i = 0; i < t->n; i++) {
        const MglTmBlk *b = &t->blk[t->order[i]];
        if (tm_evictable(t, b) && (best < 0 || b->stamp < t->blk[t->order[best]].stamp))
            best = i;
    }
    return best;
}

FxU32 mgl_tm_alloc(MglTmu *t, FxU32 size, FxU32 *ref)
{
    FxU32 a;
    int first, nb, k, s, at;
    MglTmBlk *b;
    t->last_evicts = 0;
    size = tm_align(size);
    if (size == 0 || size > MGL_TM_SPLIT || size > t->top - t->base)
        return 0;
    a = tm_place(t, size, &first, &nb);
    if (a == TM_NONE)
        return 0;
    if (!t->nfree && !nb) {         /* every slot taken: free one more */
        int v = tm_lru(t);
        if (v < 0)
            return 0;
        tm_free(t, v, 1);
        a = tm_place(t, size, &first, &nb);
        if (a == TM_NONE)
            return 0;
    }
    for (k = 0; k < nb; k++)
        tm_free(t, first, 1);       /* the victims sit together in order[] */
    s = t->freel[--t->nfree];
    b = &t->blk[s];
    b->addr = a;
    b->size = size;
    b->stamp = t->frame;
    b->ref = ref;
    b->state = MGL_TM_LIVE;
    for (at = 0; at < t->n && t->blk[t->order[at]].addr < a; at++)
        ;
    memmove(&t->order[at + 1], &t->order[at], (size_t)(t->n - at) * sizeof t->order[0]);
    t->order[at] = (FxU16)s;
    t->n++;
    t->used += size;
    if (ref)
        *ref = (FxU32)s + 1u;
    return (FxU32)s + 1u;
}

void mgl_tm_release(MglTmu *t, FxU32 handle)
{
    MglTmBlk *b;
    int i;
    if (handle == 0 || handle > MGL_TM_SLOTS)
        return;
    b = &t->blk[handle - 1u];
    if (b->state != MGL_TM_LIVE)
        return;
    if (b->ref && *b->ref == handle)
        *b->ref = 0;
    b->ref = 0;
    if (!t->reuse && b->stamp == t->frame) {
        b->state = MGL_TM_RETIRED;  /* until observed: Q19 */
        return;
    }
    i = tm_index(t, b->addr);
    if (i >= 0)
        tm_free(t, i, 0);
}

void mgl_tm_frame(MglTmu *t)
{
    int i;
    t->frame++;
    for (i = t->n - 1; i >= 0; i--)
        if (t->blk[t->order[i]].state == MGL_TM_RETIRED)
            tm_free(t, i, 0);
}
