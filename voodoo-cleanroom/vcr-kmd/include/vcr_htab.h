/*
 * vcr_htab.h - the Direct3D HAL's surface names: (DirectDraw local, handle) -> surface.
 *
 * A DirectX 7+ runtime names every surface it creates with a small integer
 * (DD_SURFACE_MORE.dwSurfaceHandle, announced by CreateSurfaceEx) and from
 * then on hands the driver only that number: a DrawPrimitives2 texture
 * stage, a SETRENDERTARGET, a TEXBLT's source and destination. The HAL keeps
 * the map (display/vcrdd_d3d.c handle_set/handle_get/handle_forget).
 *
 * Until 2026-12-23 it was one fixed table of 4096 slots. Counter-Strike:
 * Source on de_dust2 names more than 6,000 surfaces - a texture and each of
 * its mip levels are separate surfaces, in system memory and again in video
 * memory - so the table filled, every surface named after that resolved to
 * nothing, and the world drew white with block glyphs for text. Measured on
 * .124 (V5 6000), 2026-12-23: one 16,384-entry ring held 114 "surface handle
 * table full" lines and 16,215 "texture N refused: surf 00000000", handles
 * 4717-6148 (vcr-kmd/evidence/perf_1223/css_v5). Valve's stress test map,
 * with fewer textures, never filled it.
 *
 * Now: open addressing with linear probing over a power-of-two table. It
 * starts in the caller's own static table and DOUBLES into memory from the
 * caller's allocator (EngAllocMem in the display DLL) whenever a new name
 * would take more than half the slots, up to max_cap. An allocation that
 * fails leaves the table as it is: it fills to its last free slot and then
 * refuses, as the old one did, and the counters say so. Once a quarter of
 * the static table holds everything again it moves back there and frees the
 * grown memory (a game that exits gives its pool back).
 *
 * The home slot depends on the HANDLE ONLY (a multiplicative hash), never on
 * the DirectDraw local, so one surface can be found and removed by its own
 * handle without knowing its owner (vcr_htab_remove) - the DDK samples' way
 * at DestroySurface. A removal closes the gap behind it (Knuth's Algorithm R,
 * backward shift) instead of rebuilding the table: the old code rebuilt all
 * 4096 slots through a second 4096-entry array on every DestroySurface.
 * Whole-owner removal (a DirectDraw local gone) and the fallback sweep for a
 * surface by pointer are one in-place pass (vcr_htab_remove_if).
 *
 * Invariants (tests/native/test_vcr_kmd_htab.c checks them after every
 * operation): at least one slot is always free, so every probe ends; every
 * entry sits in the run of taken slots that starts at its home slot; handle 0
 * and a NULL owner are never stored.
 *
 * Pure: no Windows headers. Not thread-safe: the display DLL calls it under
 * the DirectDraw lock, as it did the old table.
 */
#ifndef VCR_HTAB_H
#define VCR_HTAB_H

#include "vcr_types.h"

typedef struct vcr_hent {
    const void *owner;          /* the DirectDraw local; NULL: the slot is free */
    vcr_u32     handle;         /* the runtime's name for the surface, never 0 */
    void       *value;          /* the surface */
} vcr_hent;

/* bytes of ZEROED memory, or NULL; and its release */
typedef void *(*vcr_htab_alloc_fn)(vcr_u32 bytes, void *ctx);
typedef void (*vcr_htab_free_fn)(void *p, void *ctx);

#define VCR_HTAB_MAX_CAP     (1u << 24)     /* sizes stay well inside 32 bits */
#define VCR_HTAB_RETRY_AFTER 64u            /* new names between growth attempts after a failure */

/* vcr_htab_set's answer */
#define VCR_HTAB_BADARG     (-1)            /* handle 0 or no owner: nothing stored */
#define VCR_HTAB_REFUSED      0             /* no free slot (and no memory to grow) */
#define VCR_HTAB_UPDATED      1             /* the name existed: it now names this surface */
#define VCR_HTAB_ADDED        2

typedef struct vcr_htab {
    vcr_hent   *e;              /* NULL until vcr_htab_init */
    vcr_u32     cap;            /* slots: a power of two */
    vcr_u32     shift;          /* 32 - log2(cap), for the hash */
    vcr_u32     live;           /* entries */
    vcr_hent   *base;           /* the caller's own table: never released */
    vcr_u32     base_cap;
    vcr_u32     max_cap;
    vcr_htab_alloc_fn alloc;    /* NULL: never grow (the old fixed table) */
    vcr_htab_free_fn  release;
    void       *ctx;
    vcr_u32     retry_in;       /* after a failed growth: new names to wait before asking again */
    /* what the table has done, for the log */
    vcr_u32     peak;           /* most entries at once */
    vcr_u32     grows;          /* doublings */
    vcr_u32     grow_failed;    /* doublings the allocator refused */
    vcr_u32     refused;        /* names that found no free slot */
    vcr_u32     shrinks;        /* moves back to the static table */
} vcr_htab;

static vcr_u32 vcr_htab_log2(vcr_u32 v)
{
    vcr_u32 n = 0;
    while (v > 1) {
        v >>= 1;
        n++;
    }
    return n;
}

/* Fibonacci hashing: the top log2(cap) bits of handle * 2^32/phi. Dense
 * handles (what the runtimes hand out) and strided ones both spread. The
 * multiply is 32-bit on the target and on the LP64 host tests alike */
static vcr_u32 vcr_htab_home(vcr_u32 handle, vcr_u32 shift)
{
    return (vcr_u32)(handle * 2654435769u) >> shift;
}

static void vcr_htab_clear(vcr_hent *e, vcr_u32 n)
{
    vcr_u32 i;
    for (i = 0; i < n; i++) {
        e[i].owner = 0;
        e[i].handle = 0;
        e[i].value = 0;
    }
}

/* into a table known to have a free slot and not to hold this name */
static void vcr_htab_place(vcr_hent *e, vcr_u32 cap, vcr_u32 shift, const vcr_hent *x)
{
    vcr_u32 m = cap - 1, i = vcr_htab_home(x->handle, shift);
    while (e[i].owner)
        i = (i + 1) & m;
    e[i] = *x;
}

static void vcr_htab_use(vcr_htab *t, vcr_hent *e, vcr_u32 cap)
{
    t->e = e;
    t->cap = cap;
    t->shift = 32 - vcr_htab_log2(cap);
}

/* base: base_cap entries, cleared here. base_cap and max_cap are powers of
 * two; 2 <= base_cap, and max_cap is held between base_cap and
 * VCR_HTAB_MAX_CAP. alloc NULL: the table never grows */
static void vcr_htab_init(vcr_htab *t, vcr_hent *base, vcr_u32 base_cap, vcr_u32 max_cap,
                          vcr_htab_alloc_fn alloc, vcr_htab_free_fn release, void *ctx)
{
    vcr_htab_clear(base, base_cap);
    t->base = base;
    t->base_cap = base_cap;
    t->max_cap = max_cap < base_cap ? base_cap : max_cap > VCR_HTAB_MAX_CAP ? VCR_HTAB_MAX_CAP
                                                                            : max_cap;
    t->alloc = alloc;
    t->release = release;
    t->ctx = ctx;
    t->live = t->retry_in = 0;
    t->peak = t->grows = t->grow_failed = t->refused = t->shrinks = 0;
    vcr_htab_use(t, base, base_cap);
}

static void *vcr_htab_get(const vcr_htab *t, const void *owner, vcr_u32 handle)
{
    vcr_u32 i, m;
    if (!t->e || !owner || !handle)
        return 0;
    m = t->cap - 1;
    for (i = vcr_htab_home(handle, t->shift); t->e[i].owner; i = (i + 1) & m)
        if (t->e[i].handle == handle && t->e[i].owner == owner)
            return t->e[i].value;
    return 0;
}

/* double: a new zeroed table, every entry placed again, the old one released
 * unless it is the caller's own */
static int vcr_htab_grow(vcr_htab *t)
{
    vcr_u32 cap = t->cap * 2, shift = t->shift - 1, i;
    vcr_hent *n;
    if (!t->alloc || cap > t->max_cap)
        return 0;
    n = (vcr_hent *)t->alloc(cap * (vcr_u32)sizeof(vcr_hent), t->ctx);
    if (!n) {
        t->grow_failed++;
        return 0;
    }
    vcr_htab_clear(n, cap);
    for (i = 0; i < t->cap; i++)
        if (t->e[i].owner)
            vcr_htab_place(n, cap, shift, &t->e[i]);
    if (t->e != t->base && t->release)
        t->release(t->e, t->ctx);
    vcr_htab_use(t, n, cap);
    t->grows++;
    return 1;
}

/* back into the caller's own table once a quarter of it holds everything:
 * half the growth threshold, so a table at the edge does not flip */
static void vcr_htab_settle(vcr_htab *t)
{
    vcr_hent *old = t->e;
    vcr_u32 cap = t->cap, i, shift = 32 - vcr_htab_log2(t->base_cap);
    if (old == t->base || t->live * 4 > t->base_cap)
        return;
    vcr_htab_clear(t->base, t->base_cap);
    for (i = 0; i < cap; i++)
        if (old[i].owner)
            vcr_htab_place(t->base, t->base_cap, shift, &old[i]);
    vcr_htab_use(t, t->base, t->base_cap);
    if (t->release)
        t->release(old, t->ctx);
    t->shrinks++;
    t->retry_in = 0;
}

static int vcr_htab_set(vcr_htab *t, const void *owner, vcr_u32 handle, void *value)
{
    vcr_u32 i, m;
    vcr_hent x;
    if (!t->e || !owner || !handle)
        return VCR_HTAB_BADARG;
    m = t->cap - 1;
    for (i = vcr_htab_home(handle, t->shift); t->e[i].owner; i = (i + 1) & m)
        if (t->e[i].handle == handle && t->e[i].owner == owner) {
            t->e[i].value = value;
            return VCR_HTAB_UPDATED;
        }
    /* a new name. More than half the slots taken: double first. A failure
     * carries on in this table and lets VCR_HTAB_RETRY_AFTER new names go by
     * (refused ones too) before it asks the allocator again */
    if ((t->live + 1) * 2 > t->cap && t->cap < t->max_cap) {
        if (t->retry_in)
            t->retry_in--;
        else if (!vcr_htab_grow(t))
            t->retry_in = VCR_HTAB_RETRY_AFTER;
    }
    if (t->live + 1 >= t->cap) {        /* the last free slot ends every probe: keep it */
        t->refused++;
        return VCR_HTAB_REFUSED;
    }
    x.owner = owner;
    x.handle = handle;
    x.value = value;
    vcr_htab_place(t->e, t->cap, t->shift, &x);
    t->live++;
    if (t->live > t->peak)
        t->peak = t->live;
    return VCR_HTAB_ADDED;
}

/* Knuth 6.4 Algorithm R (forward probing): free slot i, then move back every
 * later entry of the run whose home is not cyclically in (i, j] - it would be
 * unreachable past the hole - and free the slot it left */
static void vcr_htab_delete_at(vcr_htab *t, vcr_u32 i)
{
    vcr_u32 m = t->cap - 1, j = i, k;
    for (;;) {
        t->e[i].owner = 0;
        t->e[i].handle = 0;
        t->e[i].value = 0;
        for (;;) {
            j = (j + 1) & m;
            if (!t->e[j].owner) {
                t->live--;
                return;
            }
            k = vcr_htab_home(t->e[j].handle, t->shift);
            if (i <= j ? (i < k && k <= j) : (i < k || k <= j))
                continue;               /* reachable from its home: stays */
            break;
        }
        t->e[i] = t->e[j];
        i = j;
    }
}

/* every entry naming `value` under `handle`, whatever its owner: a surface
 * by its own handle (DestroySurface; CreateSurfaceEx's destroy notice).
 * Only the run from the handle's home slot is read. Returns how many went */
static vcr_u32 vcr_htab_remove(vcr_htab *t, vcr_u32 handle, const void *value)
{
    vcr_u32 i, m, n = 0;
    if (!t->e || !handle)
        return 0;
    m = t->cap - 1;
    i = vcr_htab_home(handle, t->shift);
    while (t->e[i].owner) {
        if (t->e[i].handle == handle && t->e[i].value == value) {
            vcr_htab_delete_at(t, i);   /* a later entry may now sit at i: look again */
            n++;
            continue;
        }
        i = (i + 1) & m;
    }
    if (n)
        vcr_htab_settle(t);
    return n;
}

/* every entry of `owner` (a DirectDraw local gone), or every entry naming
 * `value` (a surface by pointer). One pass that starts after a free slot and
 * puts each survivor back from its home slot: a survivor only ever moves back
 * towards its home, so the runs close over the holes. Returns how many went */
static vcr_u32 vcr_htab_remove_if(vcr_htab *t, const void *owner, const void *value)
{
    vcr_u32 m, s, k, n = 0;
    vcr_hent x;
    if (!t->e || (!owner && !value))
        return 0;
    m = t->cap - 1;
    for (s = 0; t->e[s].owner; s++)
        ;                               /* there is always a free slot */
    for (k = 1; k < t->cap; k++) {
        vcr_u32 i = (s + k) & m;
        if (!t->e[i].owner)
            continue;
        x = t->e[i];
        t->e[i].owner = 0;
        t->e[i].handle = 0;
        t->e[i].value = 0;
        if ((owner && x.owner == owner) || (value && x.value == value)) {
            n++;
            continue;
        }
        vcr_htab_place(t->e, t->cap, t->shift, &x);
    }
    t->live -= n;
    if (n)
        vcr_htab_settle(t);
    return n;
}

#endif /* VCR_HTAB_H */
