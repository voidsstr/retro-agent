/* test_vcr_kmd_htab.c
 *
 * The vcr-kmd Direct3D HAL's surface handle table
 * (voodoo-cleanroom/vcr-kmd/include/vcr_htab.h, used by display/vcrdd_d3d.c
 * handle_set/handle_get/handle_forget; 2026-12-23).
 *
 * The fault it fixes, measured on .124 (V5 6000) on 2026-12-23: the old table
 * was a fixed 4096 slots, Counter-Strike: Source on de_dust2 names more than
 * 6,000 surfaces, so every surface named after the table filled resolved to
 * nothing - "texture N refused: surf 00000000" for handles 4717-6148 - and the
 * world drew white. The old algorithm is reproduced below (old_*) so its
 * outcome is asserted next to the new one.
 */
#include "munit.h"
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

/* a broken table loops forever in a probe (no free slot left): fail the
 * suite instead of hanging it */
__attribute__((constructor)) static void hang_guard(void) { alarm(60); }
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_htab.h"

/* ---- an allocator that counts, and can be told to fail -------------------- */

static int    alloc_fail;               /* 1: every allocation fails */
static int    alloc_fail_pct;           /* else: this share fails */
static long   alloc_outstanding;
static long   alloc_calls;
static vcr_u32 rng = 0x2545f491u;

static vcr_u32 rnd(void)               /* xorshift32: the same run every time */
{
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

static void *t_alloc(vcr_u32 bytes, void *ctx)
{
    void *p;
    (void)ctx;
    alloc_calls++;
    if (alloc_fail || (alloc_fail_pct && (int)(rnd() % 100) < alloc_fail_pct))
        return NULL;
    p = calloc(1, bytes);
    if (p)
        alloc_outstanding++;
    return p;
}

static void t_free(void *p, void *ctx)
{
    (void)ctx;
    if (p)
        alloc_outstanding--;
    free(p);
}

static void alloc_reset(void)
{
    alloc_fail = alloc_fail_pct = 0;
    alloc_outstanding = alloc_calls = 0;
}

/* ---- the invariants, after any operation ----------------------------------- */

/* every entry reachable from its home slot without crossing a free slot, the
 * count right, a free slot left, no name twice. Returns the longest
 * displacement (slots between home and position) or -1 when broken */
static long check_table(const vcr_htab *t)
{
    vcr_u32 i, n = 0, free_slots = 0;
    long worst = 0;
    for (i = 0; i < t->cap; i++) {
        vcr_u32 k, d = 0;
        if (!t->e[i].owner) {
            free_slots++;
            continue;
        }
        n++;
        if (!t->e[i].handle)
            return -1;
        for (k = vcr_htab_home(t->e[i].handle, t->shift); k != i; k = (k + 1) & (t->cap - 1)) {
            if (!t->e[k].owner)
                return -1;              /* a hole before it: unreachable */
            if (t->e[k].owner == t->e[i].owner && t->e[k].handle == t->e[i].handle)
                return -1;              /* the same name twice */
            d++;
        }
        if ((long)d > worst)
            worst = d;
    }
    if (n != t->live || !free_slots || t->live > t->peak)
        return -1;
    if (t->shift != 32 - vcr_htab_log2(t->cap) || (t->cap & (t->cap - 1)))
        return -1;
    return worst;
}

/* ---- the table as it was until 2026-12-23 (display/vcrdd_d3d.c) ------------- */

#define OLD_MAX 4096
typedef struct { const void *l; vcr_u32 h; void *s; } old_ent;
static old_ent old_h[OLD_MAX];
static unsigned old_full;

static vcr_u32 old_slot(const void *l, vcr_u32 h)
{
    return (((vcr_u32)(uintptr_t)l >> 4) * 2654435761u + h) & (OLD_MAX - 1);
}

static void old_set(const void *l, vcr_u32 h, void *s)
{
    vcr_u32 i, k = old_slot(l, h), free_k = OLD_MAX;
    for (i = 0; i < OLD_MAX; i++, k = (k + 1) & (OLD_MAX - 1)) {
        if (old_h[k].l == l && old_h[k].h == h) {
            old_h[k].s = s;
            return;
        }
        if (!old_h[k].l) {
            if (free_k == OLD_MAX)
                free_k = k;
            break;
        }
    }
    if (free_k == OLD_MAX) {
        old_full++;                     /* "surface handle table full" */
        return;
    }
    old_h[free_k].l = l;
    old_h[free_k].h = h;
    old_h[free_k].s = s;
}

static void *old_get(const void *l, vcr_u32 h)
{
    vcr_u32 i, k = old_slot(l, h);
    if (!h)
        return NULL;
    for (i = 0; i < OLD_MAX; i++, k = (k + 1) & (OLD_MAX - 1)) {
        if (!old_h[k].l)
            return NULL;
        if (old_h[k].l == l && old_h[k].h == h)
            return old_h[k].s;
    }
    return NULL;
}

/* ---- the table the display DLL builds --------------------------------------- */

#define BASE 4096u
#define MAXC 65536u
static vcr_hent base_tab[BASE];
static char surf[70000];                /* surfaces: their addresses are all that matters */
static char lcl[4][16];                 /* DirectDraw locals */

static void dll_table(vcr_htab *t)
{
    alloc_reset();
    vcr_htab_init(t, base_tab, BASE, MAXC, t_alloc, t_free, NULL);
}

#define DUST2_PEAK 6148u                /* the highest handle the .124 ring named */

TEST(dust2_every_name_resolves) {
    vcr_htab t;
    vcr_u32 h, missing = 0, wrong = 0;
    dll_table(&t);
    for (h = 1; h <= DUST2_PEAK; h++)
        CHECK_EQ_I(vcr_htab_set(&t, lcl[0], h, &surf[h]), VCR_HTAB_ADDED);
    for (h = 1; h <= DUST2_PEAK; h++) {
        void *s = vcr_htab_get(&t, lcl[0], h);
        missing += !s;
        wrong += s && s != &surf[h];
    }
    CHECK_EQ_U(missing, 0);
    CHECK_EQ_U(wrong, 0);
    CHECK(vcr_htab_get(&t, lcl[0], 4717) == &surf[4717], "the first refused texture of the ring");
    CHECK(vcr_htab_get(&t, lcl[0], 6148) == &surf[6148], "the last");
    CHECK_EQ_U(t.cap, 16384u);          /* 4096 -> 8192 -> 16384: under half full */
    CHECK_EQ_U(t.grows, 2u);
    CHECK_EQ_U(t.refused, 0u);
    CHECK_EQ_U(t.live, DUST2_PEAK);
    CHECK(check_table(&t) >= 0, "invariants");
    CHECK_EQ_U(vcr_htab_remove_if(&t, lcl[0], NULL), DUST2_PEAK);
    CHECK_EQ_U(alloc_outstanding, 0);   /* the game gone: the pool given back */
}

/* the driver's usual clean exit: every surface destroyed one at a time
 * (Dd_DestroySurface -> VcrDdD3dSurfaceGone -> vcr_htab_remove), then the
 * local gone with nothing left in it. The pool must come back on those
 * removals alone - a review planted "remove never settles" (2026-12-23) and
 * no other test saw a grown table stay allocated after the game */
TEST(destroying_every_surface_gives_the_pool_back) {
    vcr_htab t;
    vcr_u32 h;
    dll_table(&t);
    for (h = 1; h <= DUST2_PEAK; h++)
        vcr_htab_set(&t, lcl[0], h, &surf[h]);
    CHECK_EQ_U(t.cap, 16384u);
    CHECK_EQ_I(alloc_outstanding, 1);
    for (h = 1; h <= DUST2_PEAK; h++) {
        CHECK_EQ_U(vcr_htab_remove(&t, h, &surf[h]), 1u);
        if (h % 512 == 0)
            CHECK(check_table(&t) >= 0, "invariants while draining");
    }
    CHECK_EQ_U(t.live, 0u);
    CHECK(t.e == base_tab, "back in the static table");
    CHECK_EQ_U(t.cap, BASE);
    CHECK_EQ_U(t.shrinks, 1u);
    CHECK_EQ_I(alloc_outstanding, 0);
    CHECK_EQ_U(vcr_htab_remove_if(&t, lcl[0], NULL), 0u);      /* the local gone: nothing left */
    CHECK(check_table(&t) >= 0, "invariants");
}

/* a growth the pool refused waits VCR_HTAB_RETRY_AFTER names before the next
 * try; a table that settles back into its static slots starts over, so its
 * next growth is asked for at once (the review's other planted bug: settle
 * keeping retry_in) */
TEST(settling_rearms_growth) {
    vcr_htab t;
    vcr_u32 h;
    long calls;
    dll_table(&t);
    for (h = 1; h <= BASE / 2 + 1; h++)             /* one growth: 8192 slots */
        vcr_htab_set(&t, lcl[0], h, &surf[h]);
    CHECK_EQ_U(t.cap, 2 * BASE);
    alloc_fail = 1;
    for (; h <= BASE + 1; h++)                      /* past half of 8192: that growth fails */
        CHECK_EQ_I(vcr_htab_set(&t, lcl[0], h, &surf[h]), VCR_HTAB_ADDED);
    CHECK_EQ_U(t.grow_failed, 1u);
    CHECK_EQ_U(t.retry_in, VCR_HTAB_RETRY_AFTER);
    alloc_fail = 0;
    for (h = BASE + 1; h > BASE / 4; h--)           /* destroyed by handle, to a quarter of the base */
        CHECK_EQ_U(vcr_htab_remove(&t, h, &surf[h]), 1u);
    CHECK(t.e == base_tab, "settled into the static table");
    CHECK_EQ_U(t.retry_in, 0u);
    CHECK_EQ_I(alloc_outstanding, 0);
    calls = alloc_calls;
    for (h = BASE / 4 + 1; h <= BASE / 2 + 1; h++)  /* past half of the base again */
        vcr_htab_set(&t, lcl[0], h, &surf[h]);
    CHECK_EQ_I(alloc_calls - calls, 1);             /* asked at once, not 64 names later */
    CHECK_EQ_U(t.cap, 2 * BASE);
    CHECK(check_table(&t) >= 0, "invariants");
    CHECK_EQ_U(vcr_htab_remove_if(&t, lcl[0], NULL), BASE / 2 + 1);
    CHECK_EQ_I(alloc_outstanding, 0);
}

TEST(the_old_table_refused_them) {
    vcr_u32 h, refused = 0;
    memset(old_h, 0, sizeof old_h);
    old_full = 0;
    for (h = 1; h <= DUST2_PEAK; h++)
        old_set(lcl[0], h, &surf[h]);
    for (h = 1; h <= DUST2_PEAK; h++)
        refused += !old_get(lcl[0], h);
    CHECK_EQ_U(old_full, DUST2_PEAK - OLD_MAX);     /* 2052 "table full" */
    CHECK_EQ_U(refused, DUST2_PEAK - OLD_MAX);
    CHECK(old_get(lcl[0], 4717) == NULL, "handle 4717: no surface - drawn white");
    CHECK(old_get(lcl[0], 6148) == NULL, "handle 6148: no surface");
    CHECK(old_get(lcl[0], 1) == &surf[1], "the first 4096 were fine");
}

TEST(no_memory_fills_then_refuses_and_says_so) {
    vcr_htab t;
    vcr_u32 h, added = 0, refused = 0, missing = 0;
    dll_table(&t);
    alloc_fail = 1;
    for (h = 1; h <= DUST2_PEAK; h++) {
        int r = vcr_htab_set(&t, lcl[0], h, &surf[h]);
        added += r == VCR_HTAB_ADDED;
        refused += r == VCR_HTAB_REFUSED;
    }
    CHECK_EQ_U(t.cap, BASE);            /* never grew */
    CHECK_EQ_U(added, BASE - 1);        /* the last free slot is kept: every probe ends */
    CHECK_EQ_U(refused, DUST2_PEAK - (BASE - 1));
    CHECK_EQ_U(t.refused, refused);
    CHECK(t.grow_failed >= 1, "the failure is counted");
    /* asked again only every VCR_HTAB_RETRY_AFTER new names, not on each */
    CHECK(alloc_calls >= 2 && alloc_calls <= (long)((DUST2_PEAK - BASE / 2) / VCR_HTAB_RETRY_AFTER + 2),
          "growth retries are spaced");
    for (h = 1; h < BASE; h++)
        missing += vcr_htab_get(&t, lcl[0], h) != &surf[h];
    CHECK_EQ_U(missing, 0);
    CHECK(vcr_htab_get(&t, lcl[0], DUST2_PEAK) == NULL, "a refused name is absent, the probe ends");
    CHECK(check_table(&t) >= 0, "invariants");
    /* memory again: the next name grows the table (after the spacing) */
    alloc_fail = 0;
    CHECK_EQ_U(vcr_htab_remove_if(&t, lcl[0], NULL), BASE - 1);
    CHECK_EQ_U(t.live, 0);
    for (h = 1; h <= DUST2_PEAK; h++)
        CHECK_EQ_I(vcr_htab_set(&t, lcl[0], h, &surf[h]), VCR_HTAB_ADDED);
    CHECK_EQ_U(t.cap, 16384u);
    CHECK_EQ_U(vcr_htab_remove_if(&t, lcl[0], NULL), DUST2_PEAK);
    CHECK_EQ_U(alloc_outstanding, 0);
}

TEST(growth_stops_at_the_ceiling) {
    static vcr_hent small[4];
    vcr_htab t;
    vcr_u32 h, refused = 0;
    alloc_reset();
    vcr_htab_init(&t, small, 4, 16, t_alloc, t_free, NULL);
    for (h = 1; h <= 100; h++)
        refused += vcr_htab_set(&t, lcl[1], h, &surf[h]) == VCR_HTAB_REFUSED;
    CHECK_EQ_U(t.cap, 16u);
    CHECK_EQ_U(t.live, 15u);
    CHECK_EQ_U(refused, 85u);
    CHECK_EQ_U(t.grow_failed, 0u);      /* the ceiling is not a failed allocation */
    CHECK(check_table(&t) >= 0, "invariants");
    vcr_htab_remove_if(&t, lcl[1], NULL);
    CHECK_EQ_U(alloc_outstanding, 0);
}

/* handles whose home slot (for this shift) is `slot` */
static vcr_u32 same_home(vcr_u32 shift, vcr_u32 slot, vcr_u32 *out, vcr_u32 n)
{
    vcr_u32 h, got = 0;
    for (h = 1; got < n && h < 1000000u; h++)
        if (vcr_htab_home(h, shift) == slot)
            out[got++] = h;
    return got;
}

TEST(a_removal_inside_a_run_keeps_the_rest_reachable) {
    static vcr_hent small[8];
    vcr_htab t;
    vcr_u32 hs[4], i, slot;
    for (slot = 3; slot <= 7; slot += 4) {      /* inside the table, and wrapping past its end */
        vcr_htab_init(&t, small, 8, 8, NULL, NULL, NULL);
        CHECK_EQ_U(same_home(t.shift, slot, hs, 4), 4);
        for (i = 0; i < 4; i++)
            CHECK_EQ_I(vcr_htab_set(&t, lcl[0], hs[i], &surf[i]), VCR_HTAB_ADDED);
        CHECK(check_table(&t) == 3, "one run of four, the last three slots displaced");
        CHECK_EQ_U(vcr_htab_remove(&t, hs[1], &surf[1]), 1);   /* the second of the run */
        CHECK(vcr_htab_get(&t, lcl[0], hs[0]) == &surf[0], "before the hole");
        CHECK(vcr_htab_get(&t, lcl[0], hs[2]) == &surf[2], "after the hole: moved back");
        CHECK(vcr_htab_get(&t, lcl[0], hs[3]) == &surf[3], "the end of the run");
        CHECK(vcr_htab_get(&t, lcl[0], hs[1]) == NULL, "gone");
        CHECK(check_table(&t) >= 0, "invariants");
        CHECK_EQ_U(vcr_htab_remove(&t, hs[0], &surf[0]), 1);   /* the head of the run */
        CHECK(vcr_htab_get(&t, lcl[0], hs[3]) == &surf[3], "still reachable");
        CHECK_EQ_U(t.live, 2);
        CHECK(check_table(&t) >= 0, "invariants");
    }
}

TEST(a_wrapped_run_keeps_an_entry_that_is_already_home) {
    static vcr_hent small[8];
    vcr_htab t;
    vcr_u32 at7[2], at0[1];
    /* a run over the end of the table with mixed homes: slot 7 holds a name
     * whose home is 7, slot 0 one whose home is 0, slot 1 a second home-7
     * name. Removing slot 7 must leave the home-0 name where it is and move
     * the home-7 name from slot 1 back over the end to 7 (Algorithm R's
     * wrapped case) */
    vcr_htab_init(&t, small, 8, 8, NULL, NULL, NULL);
    CHECK_EQ_U(same_home(t.shift, 7, at7, 2), 2);
    CHECK_EQ_U(same_home(t.shift, 0, at0, 1), 1);
    vcr_htab_set(&t, lcl[0], at7[0], &surf[1]);     /* slot 7 */
    vcr_htab_set(&t, lcl[0], at0[0], &surf[2]);     /* slot 0, its home */
    vcr_htab_set(&t, lcl[0], at7[1], &surf[3]);     /* slot 1, home 7 */
    CHECK(t.e[7].handle == at7[0] && t.e[0].handle == at0[0] && t.e[1].handle == at7[1],
          "the layout the case needs");
    CHECK_EQ_U(vcr_htab_remove(&t, at7[0], &surf[1]), 1);
    /* the home-0 entry stays where it is; the home-7 entry at 1 goes back to 7 */
    CHECK(t.e[0].handle == at0[0], "already at its home: stays");
    CHECK(t.e[7].handle == at7[1], "moved back over the end of the table");
    CHECK(vcr_htab_get(&t, lcl[0], at0[0]) == &surf[2], "reachable");
    CHECK(vcr_htab_get(&t, lcl[0], at7[1]) == &surf[3], "reachable");
    CHECK(check_table(&t) >= 0, "invariants");
}

TEST(a_removal_takes_only_the_surface_it_names) {
    vcr_htab t;
    dll_table(&t);
    /* two processes, one handle number, two surfaces */
    vcr_htab_set(&t, lcl[0], 77, &surf[1]);
    vcr_htab_set(&t, lcl[1], 77, &surf[2]);
    CHECK_EQ_U(vcr_htab_remove(&t, 77, &surf[3]), 0);           /* not named 77 */
    CHECK_EQ_U(vcr_htab_remove(&t, 78, &surf[1]), 0);           /* not under 78 */
    CHECK_EQ_U(vcr_htab_remove(&t, 77, &surf[1]), 1);
    CHECK(vcr_htab_get(&t, lcl[0], 77) == NULL, "process 0's name gone");
    CHECK(vcr_htab_get(&t, lcl[1], 77) == &surf[2], "process 1's untouched");
    CHECK_EQ_I(vcr_htab_set(&t, lcl[1], 77, &surf[4]), VCR_HTAB_UPDATED);  /* a name reused */
    CHECK(vcr_htab_get(&t, lcl[1], 77) == &surf[4], "the new surface");
    CHECK_EQ_U(t.live, 1);
    CHECK(check_table(&t) >= 0, "invariants");
    /* one surface, one handle, two locals (a shared surface): both names go */
    vcr_htab_set(&t, lcl[0], 90, &surf[9]);
    vcr_htab_set(&t, lcl[2], 90, &surf[9]);
    CHECK_EQ_U(vcr_htab_remove(&t, 90, &surf[9]), 2);
    CHECK(vcr_htab_get(&t, lcl[0], 90) == NULL && vcr_htab_get(&t, lcl[2], 90) == NULL, "both gone");
    CHECK(check_table(&t) >= 0, "invariants");
}

TEST(a_local_gone_takes_all_its_names_and_only_those) {
    vcr_htab t;
    vcr_u32 h, o, bad = 0;
    dll_table(&t);
    for (o = 0; o < 3; o++)
        for (h = 1; h <= 3000; h++)
            vcr_htab_set(&t, lcl[o], h, &surf[o * 3000 + h]);
    CHECK_EQ_U(t.live, 9000);
    CHECK_EQ_U(vcr_htab_remove_if(&t, lcl[1], NULL), 3000);
    for (o = 0; o < 3; o++)
        for (h = 1; h <= 3000; h++) {
            void *s = vcr_htab_get(&t, lcl[o], h);
            bad += o == 1 ? s != NULL : s != &surf[o * 3000 + h];
        }
    CHECK_EQ_U(bad, 0);
    CHECK_EQ_U(t.live, 6000);
    CHECK(check_table(&t) >= 0, "invariants");
    vcr_htab_remove_if(&t, lcl[0], NULL);
    vcr_htab_remove_if(&t, lcl[2], NULL);
    CHECK_EQ_U(t.live, 0);
    CHECK(t.e == base_tab, "back in the static table");
    CHECK_EQ_U(alloc_outstanding, 0);
    CHECK(t.shrinks >= 1, "counted");
}

TEST(the_sweep_finds_a_surface_under_any_name) {
    vcr_htab t;
    dll_table(&t);
    vcr_htab_set(&t, lcl[0], 10, &surf[5]);
    vcr_htab_set(&t, lcl[0], 11, &surf[5]);     /* the same surface named twice */
    vcr_htab_set(&t, lcl[2], 10, &surf[5]);
    vcr_htab_set(&t, lcl[0], 12, &surf[6]);
    CHECK_EQ_U(vcr_htab_remove_if(&t, NULL, &surf[5]), 3);
    CHECK(vcr_htab_get(&t, lcl[0], 12) == &surf[6], "another surface stays");
    CHECK_EQ_U(t.live, 1);
    CHECK(check_table(&t) >= 0, "invariants");
}

TEST(nothing_is_stored_for_handle_0_or_no_owner) {
    vcr_htab t;
    dll_table(&t);
    CHECK_EQ_I(vcr_htab_set(&t, lcl[0], 0, &surf[1]), VCR_HTAB_BADARG);
    CHECK_EQ_I(vcr_htab_set(&t, NULL, 5, &surf[1]), VCR_HTAB_BADARG);
    CHECK(vcr_htab_get(&t, lcl[0], 0) == NULL, "handle 0 names nothing");
    CHECK_EQ_U(vcr_htab_remove(&t, 0, &surf[1]), 0);
    CHECK_EQ_U(vcr_htab_remove_if(&t, NULL, NULL), 0);
    CHECK_EQ_U(t.live, 0);
    CHECK_EQ_U(t.refused, 0);
}

TEST(strided_handles_spread) {
    vcr_htab t;
    vcr_u32 k, missing = 0;
    long worst;
    dll_table(&t);
    for (k = 1; k <= 3000; k++)                 /* every 4096th: a mask would put all in one slot */
        vcr_htab_set(&t, lcl[0], k * 4096u, &surf[k]);
    for (k = 1; k <= 3000; k++)
        missing += vcr_htab_get(&t, lcl[0], k * 4096u) != &surf[k];
    CHECK_EQ_U(missing, 0);
    worst = check_table(&t);
    CHECK(worst >= 0 && worst < 64, "short probes");
    vcr_htab_remove_if(&t, lcl[0], NULL);
    CHECK_EQ_U(alloc_outstanding, 0);
}

/* ---- a long random run against a plain model -------------------------------- */

#define HMAX 9000u
static void *model[3][HMAX + 1];

static vcr_u32 model_count(int o, const void *v, vcr_u32 hmax)
{
    vcr_u32 n = 0, oo, hh;
    for (oo = 0; oo < 3; oo++)
        for (hh = 1; hh <= hmax; hh++)
            if ((o < 0 || (vcr_u32)o == oo) && model[oo][hh] && (!v || model[oo][hh] == v))
                n++;
    return n;
}

/* hmax handles per local, three locals; tables from base_cap to max_cap */
static void random_run(vcr_hent *base, vcr_u32 base_cap, vcr_u32 max_cap, vcr_u32 hmax,
                       vcr_u32 ops, vcr_u32 seed)
{
    vcr_htab t;
    vcr_u32 op, h, o, bad = 0, broken = 0, refusals_ok = 1;
    alloc_reset();
    vcr_htab_init(&t, base, base_cap, max_cap, t_alloc, t_free, NULL);
    alloc_fail_pct = 10;
    memset(model, 0, sizeof model);
    rng = seed;
    for (op = 0; op < ops; op++) {
        vcr_u32 r = rnd() % 10000;
        o = rnd() % 3;
        h = 1 + rnd() % hmax;
        if (r < 5500) {                                 /* name (or rename) a surface */
            void *v = &surf[rnd() % 60000];
            int rc = vcr_htab_set(&t, lcl[o], h, v);
            if (rc == VCR_HTAB_ADDED || rc == VCR_HTAB_UPDATED) {
                if ((rc == VCR_HTAB_UPDATED) != (model[o][h] != NULL))
                    bad++;
                model[o][h] = v;
            } else if (rc != VCR_HTAB_REFUSED || t.live + 1 < t.cap)
                refusals_ok = 0;                        /* a refusal only when truly full */
        } else if (r < 8500) {                          /* a surface destroyed, by its handle */
            void *v = model[o][h] ? model[o][h] : (void *)&surf[rnd() % 60000];
            vcr_u32 want = 0, oo, got;
            for (oo = 0; oo < 3; oo++)
                want += model[oo][h] == v;
            got = vcr_htab_remove(&t, h, v);
            if (got != want)
                bad++;
            for (oo = 0; oo < 3; oo++)
                if (model[oo][h] == v)
                    model[oo][h] = NULL;
        } else if (r < 8502) {                          /* a DirectDraw local gone (rare) */
            vcr_u32 want = model_count((int)o, NULL, hmax), hh;
            if (vcr_htab_remove_if(&t, lcl[o], NULL) != want)
                bad++;
            for (hh = 1; hh <= hmax; hh++)
                model[o][hh] = NULL;
        } else if (r < 8510) {                          /* the sweep, by pointer */
            void *v = model[o][h] ? model[o][h] : (void *)&surf[rnd() % 60000];
            vcr_u32 want = model_count(-1, v, hmax), oo, hh;
            if (vcr_htab_remove_if(&t, NULL, v) != want)
                bad++;
            for (oo = 0; oo < 3; oo++)
                for (hh = 1; hh <= hmax; hh++)
                    if (model[oo][hh] == v)
                        model[oo][hh] = NULL;
        } else {                                        /* a lookup */
            if (vcr_htab_get(&t, lcl[o], h) != model[o][h])
                bad++;
        }
        if ((op & 255) == 0 && check_table(&t) < 0)
            broken++;
        if (op % (ops / 5) == ops / 5 - 1) {                    /* every process gone: the table empties */
            vcr_u32 oo, hh;
            for (oo = 0; oo < 3; oo++) {
                if (vcr_htab_remove_if(&t, lcl[oo], NULL) != model_count((int)oo, NULL, hmax))
                    bad++;
                for (hh = 1; hh <= hmax; hh++)
                    model[oo][hh] = NULL;
            }
            if (t.live || t.e != base)
                broken++;
        }
    }
    CHECK_EQ_U(bad, 0);
    CHECK_EQ_U(broken, 0);
    CHECK(refusals_ok, "refused only with no free slot to give");
    CHECK(check_table(&t) >= 0, "invariants at the end");
    for (o = 0; o < 3; o++)
        for (h = 1; h <= hmax; h++)
            if (vcr_htab_get(&t, lcl[o], h) != model[o][h])
                bad++;
    CHECK_EQ_U(bad, 0);
    if (!(t.grows >= 1 && t.grow_failed >= 1 && t.shrinks >= 1))
        fprintf(stderr, "    grows %u failed %u shrinks %u peak %u cap %u\n", t.grows, t.grow_failed,
                t.shrinks, t.peak, t.cap);
    CHECK(t.grows >= 1 && t.grow_failed >= 1 && t.shrinks >= 1, "every path ran");
    for (o = 0; o < 3; o++)
        vcr_htab_remove_if(&t, lcl[o], NULL);
    CHECK_EQ_U(t.live, 0);
    CHECK_EQ_U(alloc_outstanding, 0);
}

TEST(a_random_run_matches_a_model) {
    random_run(base_tab, BASE, MAXC, HMAX, 200000u, 0x9e3779b9u);   /* the display DLL's table */
}

TEST(a_random_run_in_a_tiny_table_matches_a_model) {
    static vcr_hent tiny[8];
    /* 8 to 32 slots for 3 x 40 names: full tables, refusals and runs over the
     * end of the table on almost every operation */
    random_run(tiny, 8, 32, 40, 200000u, 0x7f4a7c15u);
}

MUNIT_MAIN("vcr-kmd surface handle table", {
    RUN(dust2_every_name_resolves);
    RUN(destroying_every_surface_gives_the_pool_back);
    RUN(settling_rearms_growth);
    RUN(the_old_table_refused_them);
    RUN(no_memory_fills_then_refuses_and_says_so);
    RUN(growth_stops_at_the_ceiling);
    RUN(a_removal_inside_a_run_keeps_the_rest_reachable);
    RUN(a_wrapped_run_keeps_an_entry_that_is_already_home);
    RUN(a_removal_takes_only_the_surface_it_names);
    RUN(a_local_gone_takes_all_its_names_and_only_those);
    RUN(the_sweep_finds_a_surface_under_any_name);
    RUN(nothing_is_stored_for_handle_0_or_no_owner);
    RUN(strided_handles_spread);
    RUN(a_random_run_matches_a_model);
    RUN(a_random_run_in_a_tiny_table_matches_a_model);
})
