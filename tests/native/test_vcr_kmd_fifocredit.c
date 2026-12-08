/* test_vcr_kmd_fifocredit.c - TRUE-SOURCE test of voodoo-cleanroom/vcr-kmd/
 * include/vcr_fifocredit.h: the PCI FIFO's free count spent as credit by the
 * Direct3D HAL (Diag\D3DFastSetup bit 1, design G48, 2026-12-07).
 *
 * The header's rule against a MODEL FIFO - 31 entries, status[4:0] = the empty
 * count, a low-water mark of 10 (what the miniport programs on .124,
 * Diag\PciLowThresh) and a chip that retires one entry every `period` CPU
 * accesses (0 = at once). Two transports drive it, as display/vcrdd_3d.c
 * emit() and display/vcrdd_2d.c VcrDdRoom / VcrDd3dRoom do:
 *   old  the proven one: a VcrDdRoom(n) status loop, then the vertex's n writes;
 *   new  the credit: the whole vertex out of the credit when it holds n, else a
 *        write at a time, a status read (refill) only when it has run out.
 * What it proves, each with the old value beside the fixed one:
 *   - status reads per 1000 triangles: 3000 at every stage count before; with
 *     the reserve 1286 / 1715 / 2143 (0/1/2 stages, ceil(27000/21) ...); with
 *     the G58 payload (D3DFastSetup 0x13) 1572 for two stages (33 x 1000 / 21);
 *     with no reserve (bit 6) 871 / 1162 / 1452;
 *   - a slow chip: the proven path writes into the retry zone (fewer empty
 *     entries than the mark - a CPU held on a retried write no SPIN_CAP
 *     bounds); the credit path never does, and waits;
 *   - a stalled chip: the take gives up after exactly the cap of reads, every
 *     write it made was paid for, none of them in the retry zone;
 *   - a drop forces a read; the reserve is cut so every take is reachable;
 *     verify catches a write nobody charged and never fires without one;
 *   - (2026-12-07 review) a zero take on a FIFO below the reserve claims only
 *     what it read, so ONE foreign burst on a slow chip is ONE miss (it was
 *     two); the credit runs only where every take fits above the whole
 *     reserve (vcr_cr_fits: full >= reserve + 12 - a short-learned free count
 *     cut the reserve below the mark); and a mark that MOVED (h5 Glide's
 *     SST_PCI_LOWTHRESH) while the reserve kept the old one writes into the
 *     new retry zone - which is why a stale mark is read again.
 * The writes are the same in both transports by construction (emit() writes
 * the same list); tests/python/test_vcr_kmd_fastsetup.py runs the TRUE emitter
 * against the build before the change.
 */
#include <string.h>
#include "munit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_fifocredit.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_vtxplan.h"

#define DEPTH       31u         /* status[4:0] with the FIFO empty (.124: "FIFO free when empty 31") */
#define MARK        10u         /* pciInit0 low-water mark on .124 */
#define CAP         64u         /* SPIN_CAP for the model: small, the bound is the point */

typedef struct fifo {
    unsigned used;              /* entries queued */
    unsigned period;            /* the chip retires one entry every `period` CPU accesses; 0 = at once */
    unsigned tick;
    unsigned stall_after;       /* the chip stops for good after this many writes (0 = never) */
    unsigned mark;              /* the low-water mark the chip HOLDS (MARK unless a test moves it) */
    unsigned writes, reads, zone, overflow;
    unsigned min_free;          /* the fewest empty entries any write found */
} fifo;

static void fifo_init(fifo *f, unsigned period)
{
    memset(f, 0, sizeof *f);
    f->period = period;
    f->mark = MARK;
    f->min_free = DEPTH;
}

/* one CPU access's worth of chip time */
static void fifo_tick(fifo *f)
{
    if (f->stall_after && f->writes >= f->stall_after)
        return;
    if (!f->period) {
        f->used = 0;
        return;
    }
    if (++f->tick >= f->period) {
        f->tick = 0;
        if (f->used)
            f->used--;
    }
}

/* a status read: the empty count */
static unsigned fifo_read(fifo *f)
{
    unsigned free = DEPTH - f->used;
    f->reads++;
    fifo_tick(f);
    return free;
}

/* one register write arriving at the chip */
static void fifo_write(fifo *f)
{
    unsigned free = DEPTH - f->used;
    if (free < f->min_free)
        f->min_free = free;
    if (free < f->mark)
        f->zone++;              /* the real chip RETRIES this write */
    if (!free)
        f->overflow++;
    else
        f->used++;
    f->writes++;
    fifo_tick(f);
}

/* ---- the proven transport: VcrDdRoom(n), then n writes ------------------------------- */

static int old_vertex(fifo *f, unsigned n)
{
    unsigned i;
    for (i = 0; i < CAP; i++)
        if (fifo_read(f) >= n)
            break;
    if (i == CAP)
        return 0;
    for (i = 0; i < n; i++)
        fifo_write(f);
    return 1;
}

/* ---- the credit: VcrDd3dRoom's credit path and emit()'s, on the header -------------- */

/* the refill as it was before the 2026-12-07 review - the reserve claimed
 * whole (held = r) even when the read found fewer empty entries - kept only
 * so the tests can show the old count beside the fixed one */
static int old_refill(vcr_credit *c, unsigned free, unsigned n)
{
    unsigned r = vcr_cr_reserve_for(c, n), room = free > r ? free - r : 0;
    if (room < n)
        return 0;
    c->credit = room - n;
    c->held = r;
    c->entries += n;
    return 1;
}

static int g_old_refill;        /* 1: take() refills the old way */

static int take(fifo *f, vcr_credit *c, unsigned n, int verify)
{
    unsigned i, fr;
    if (!verify && vcr_cr_charge(c, n))
        return 1;
    for (i = 0; i < CAP; i++) {
        fr = fifo_read(f);
        c->reads++;
        if (i == 0 && verify && !vcr_cr_honest(c, fr))
            c->misses++;
        if (g_old_refill ? old_refill(c, fr, n) : vcr_cr_refill(c, fr, n)) {
            c->waits += i;
            return 1;
        }
    }
    vcr_cr_drop(c);
    return 0;
}

static int new_vertex(fifo *f, vcr_credit *c, unsigned n, int verify)
{
    unsigned i;
    if (verify) {
        if (!take(f, c, 0, 1))
            return 0;
    } else if (vcr_cr_charge(c, n)) {
        for (i = 0; i < n; i++)
            fifo_write(f);
        return 1;
    }
    for (i = 0; i < n; i++) {
        if (!vcr_cr_charge(c, 1) && !take(f, c, 1, verify))
            return 0;
        fifo_write(f);
    }
    return 1;
}

static void credit_init(vcr_credit *c, unsigned reserve)
{
    memset(c, 0, sizeof *c);
    c->full = DEPTH;
    c->reserve = reserve;
}

/* 1000 triangles of three vertices of n entries each (the command included) */
static unsigned old_reads(unsigned n, unsigned period, unsigned *zone)
{
    fifo f;
    unsigned t, v;
    fifo_init(&f, period);
    for (t = 0; t < 1000; t++)
        for (v = 0; v < 3; v++)
            old_vertex(&f, n);
    if (zone)
        *zone = f.zone;
    return f.reads;
}

static unsigned new_reads(unsigned n, unsigned reserve, unsigned period, fifo *out, vcr_credit *cout)
{
    fifo f;
    vcr_credit c;
    unsigned t, v;
    fifo_init(&f, period);
    credit_init(&c, reserve);
    for (t = 0; t < 1000; t++)
        for (v = 0; v < 3; v++)
            new_vertex(&f, &c, n, 0);
    if (out)
        *out = f;
    if (cout)
        *cout = c;
    return f.reads;
}

/* the per-vertex entries of today's vertex: 9/12/15 = vcr_vtx_words + 1 */
static unsigned entries(unsigned stages, unsigned fast)
{
    unsigned sm = SM_RGB | SM_A | SM_Z | SM_WFBI | (stages ? SM_W0 | SM_ST0 : 0) |
                  (stages > 1 ? SM_W1 | SM_ST1 : 0);
    vcr_vtx_facts f = { 1, 0 };
    sm = vcr_vtx_setup(sm, fast, &f);
    return vcr_vtx_words(sm, (fast & VCR_FS_PACKED) != 0) + 1;
}

TEST(old_room_reads_three_per_triangle) {
    /* the measured shape (SS2 on .124: 3912 status reads for ~1058 triangles
     * a frame, the state writes included): one read a vertex, whatever it carries */
    unsigned zone;
    CHECK_EQ_U(entries(0, 0), 9);
    CHECK_EQ_U(entries(1, 0), 12);
    CHECK_EQ_U(entries(2, 0), 15);
    CHECK_EQ_U(old_reads(9, 0, &zone), 3000);
    CHECK_EQ_U(zone, 0);
    CHECK_EQ_U(old_reads(12, 0, NULL), 3000);
    CHECK_EQ_U(old_reads(15, 0, NULL), 3000);
}

TEST(credit_reads_per_triangle_with_the_reserve) {
    /* one read buys 31 - 10 = 21 entries; spent a write at a time it pays for
     * ceil(entries / 21) reads - and never a write below the mark */
    fifo f;
    vcr_credit c;
    CHECK_EQ_U(new_reads(9, MARK, 0, &f, &c), 1286);        /* ceil(27000 / 21) */
    CHECK_EQ_U(f.zone, 0);
    CHECK_EQ_U(f.overflow, 0);
    CHECK_EQ_U(f.writes, 27000);
    CHECK_EQ_U(c.entries, 27000);           /* every write charged */
    CHECK_EQ_U(c.waits, 0);                 /* the chip kept up */
    CHECK_EQ_U(new_reads(12, MARK, 0, &f, NULL), 1715);     /* ceil(36000 / 21) */
    CHECK_EQ_U(f.zone, 0);
    CHECK_EQ_U(new_reads(15, MARK, 0, &f, NULL), 2143);     /* ceil(45000 / 21) */
    CHECK_EQ_U(f.zone, 0);
    CHECK_EQ_U(f.writes, 45000);
    /* the old value at each: 3000 */
    CHECK_EQ_U(old_reads(15, 0, NULL), 3000);
}

TEST(the_vertex_diet_two_stage_reads_and_writes) {
    /* 1000 two-stage triangles (System Shock 2's world: base + lightmap):
     *   D3DFastSetup 0     45 writes and 3 reads a triangle   (45000 / 3000)
     *   0x02 credit        45 writes, 2143 reads per 1000
     *   0x13 + packed + W1 from W0: 33 writes, 1572 reads per 1000 */
    fifo f;
    CHECK_EQ_U(3 * entries(2, 0), 45);
    CHECK_EQ_U(3 * entries(2, VCR_FS_PACKED), 36);
    CHECK_EQ_U(3 * entries(2, VCR_FS_PACKED | VCR_FS_W1SHARE), 33);
    CHECK_EQ_U(old_reads(entries(2, 0), 0, NULL), 3000);
    CHECK_EQ_U(new_reads(entries(2, VCR_FS_CREDIT), MARK, 0, &f, NULL), 2143);
    CHECK_EQ_U(f.writes, 45000);
    CHECK_EQ_U(new_reads(entries(2, 0x13), MARK, 0, &f, NULL), 1572);   /* ceil(33000 / 21) */
    CHECK_EQ_U(f.writes, 33000);
    CHECK_EQ_U(f.zone, 0);
    /* one stage packed: 27 writes, ceil(27000 / 21) */
    CHECK_EQ_U(new_reads(entries(1, 0x13), MARK, 0, &f, NULL), 1286);
    CHECK_EQ_U(f.writes, 27000);
}

TEST(credit_reads_without_reserve) {
    /* bit 6 (supervised only): the whole free count - 31 a read */
    fifo f;
    CHECK_EQ_U(new_reads(9, 0, 0, &f, NULL), 871);          /* ceil(27000 / 31) */
    CHECK_EQ_U(new_reads(12, 0, 0, &f, NULL), 1162);        /* ceil(36000 / 31) */
    CHECK_EQ_U(new_reads(15, 0, 0, &f, NULL), 1452);        /* ceil(45000 / 31) */
    CHECK_EQ_U(f.overflow, 0);
}

TEST(a_slow_chip_never_meets_a_retried_write_on_the_credit_path) {
    /* the chip retires one entry per 4 CPU accesses - big triangles, the chip
     * the bottleneck. The proven path waits for free >= n and then writes n:
     * it reaches the retry zone (the OLD-BUGGY value the reserve exists for).
     * The credit never lets the empty count fall below the mark */
    fifo f;
    vcr_credit c;
    unsigned zone = 0;
    old_reads(15, 4, &zone);
    CHECK(zone > 0, "the proven path writes into the retry zone on a slow chip");
    new_reads(15, MARK, 4, &f, &c);
    CHECK_EQ_U(f.zone, 0);
    CHECK_EQ_U(f.overflow, 0);
    CHECK(f.min_free >= MARK, "never below the low-water mark");
    CHECK(c.waits > 0, "the refill waited for the chip");
    CHECK_EQ_U(f.writes, 45000);            /* and every write was made */
}

TEST(a_stalled_chip_gives_up_bounded) {
    /* the chip stops for good at its 100th write (it never retires that
     * one): the credit spends what it was given, then every refill read
     * finds too little room - the take fails after exactly CAP reads, and the
     * FIFO ends EXACTLY at the mark: everything written was paid for, nothing
     * below the reserve */
    fifo f;
    vcr_credit c;
    unsigned t, v, ok = 1, reads_before;
    fifo_init(&f, 0);
    f.stall_after = 100;
    credit_init(&c, MARK);
    for (t = 0; t < 1000 && ok; t++)
        for (v = 0; v < 3 && ok; v++)
            ok = (unsigned)new_vertex(&f, &c, 15, 0);
    CHECK_EQ_U(ok, 0);
    CHECK_EQ_U(f.zone, 0);
    CHECK_EQ_U(f.overflow, 0);
    CHECK_EQ_U(DEPTH - f.used, MARK);                /* stopped at the mark, not below */
    CHECK_EQ_U(f.writes, 99 + (DEPTH - MARK));       /* 99 retired, then 21 queued */
    CHECK_EQ_U(c.credit, 0);                         /* a give-up holds nothing */
    /* the failing take made exactly CAP reads */
    reads_before = f.reads;
    CHECK_EQ_U(take(&f, &c, 1, 0), 0);
    CHECK_EQ_U(f.reads - reads_before, CAP);
}

TEST(drop_forces_a_read) {
    fifo f;
    vcr_credit c;
    fifo_init(&f, 0);
    credit_init(&c, MARK);
    CHECK_EQ_U(take(&f, &c, 1, 0), 1);
    CHECK_EQ_U(f.reads, 1);
    CHECK_EQ_U(c.credit, 20);
    CHECK_EQ_U(take(&f, &c, 5, 0), 1);               /* out of the credit: no read */
    CHECK_EQ_U(f.reads, 1);
    CHECK_EQ_U(c.credit, 15);
    vcr_cr_drop(&c);                                 /* another writer (VcrDdRoom, a sync) */
    CHECK_EQ_U(c.credit, 0);
    CHECK_EQ_U(c.held, 0);
    CHECK_EQ_U(take(&f, &c, 1, 0), 1);
    CHECK_EQ_U(f.reads, 2);
}

TEST(the_reserve_is_cut_so_every_take_is_reachable) {
    /* the BACKSTOP: a mark read back as 31 (a bad Diag\PciLowThresh, a dead
     * bus) is refused at the arming now (vcr_cr_fits, below), but the header
     * alone still never spins: a take of n <= full succeeds on an empty FIFO.
     * Old-buggy shape: room = free - 31 = 0, and the take spins to SPIN_CAP */
    vcr_credit c;
    credit_init(&c, 31);
    CHECK_EQ_U(vcr_cr_reserve_for(&c, 15), 16);
    CHECK_EQ_U(vcr_cr_refill(&c, 31, 15), 1);
    CHECK_EQ_U(c.credit, 0);
    CHECK_EQ_U(c.held, 16);
    CHECK_EQ_U(vcr_cr_refill(&c, 31, 1), 1);
    CHECK_EQ_U(c.credit, 0);                         /* room 1: one write a read */
    CHECK_EQ_U(vcr_cr_refill(&c, 31, 31), 1);        /* n = full: the whole FIFO, reserve 0 */
    CHECK_EQ_U(c.held, 0);
    CHECK_EQ_U(vcr_cr_refill(&c, 31, 32), 0);        /* n > full is never reachable, as VcrDdRoom */
    /* the mark itself as the reserve on .124 */
    credit_init(&c, MARK);
    CHECK_EQ_U(vcr_cr_reserve_for(&c, 1), MARK);
    CHECK_EQ_U(vcr_cr_reserve_for(&c, 12), MARK);    /* VcrDd3dState's 12: 31 - 12 = 19 > 10 */
    CHECK_EQ_U(vcr_cr_reserve_for(&c, 22), 9);       /* only a take above 21 cuts it */
    CHECK_EQ_U(vcr_cr_refill(&c, 20, 12), 0);        /* 20 - 10 = 10 < 12: read again */
    CHECK_EQ_U(vcr_cr_refill(&c, 22, 12), 1);
    CHECK_EQ_U(c.credit, 0);
}

TEST(verify_finds_a_foreign_writer) {
    /* VCR_FS_VERIFY reads before every vertex and checks free >= credit +
     * held BEFORE acting on the read. No foreign writer: no miss, at any
     * chip speed */
    static const unsigned periods[] = { 0, 2, 4, 7 };
    unsigned p, t, v;
    for (p = 0; p < sizeof periods / sizeof periods[0]; p++) {
        fifo f;
        vcr_credit c;
        fifo_init(&f, periods[p]);
        credit_init(&c, MARK);
        for (t = 0; t < 1000; t++)
            for (v = 0; v < 3; v++)
                CHECK_EQ_U(new_vertex(&f, &c, 15, 1), 1);
        CHECK_EQ_U(c.misses, 0);
        CHECK_EQ_U(f.zone, 0);
        CHECK_EQ_U(f.writes, 45000);
        if (!periods[p])                             /* a chip that keeps up: a read a vertex, */
            CHECK_EQ_U(f.reads, 3000);               /* today's count - verify buys no speed */
    }
    /* entries written behind the credit's back (another thread's LFB writes
     * while the call was preempted): the next verify read misses - and acts
     * on what it read, so the vertex is still written and nothing below the
     * mark */
    {
        fifo f;
        vcr_credit c;
        unsigned k;
        fifo_init(&f, 2);
        credit_init(&c, MARK);
        CHECK_EQ_U(new_vertex(&f, &c, 15, 1), 1);
        CHECK_EQ_U(c.misses, 0);
        CHECK(vcr_cr_honest(&c, DEPTH - f.used), "honest with no other writer");
        /* the fewest foreign entries that the claim can see */
        k = (DEPTH - f.used) - (c.credit + c.held) + 1;
        f.used += k;                                 /* written by nobody we know of */
        CHECK(!vcr_cr_honest(&c, DEPTH - f.used), "uncharged entries are seen");
        CHECK_EQ_U(new_vertex(&f, &c, 15, 1), 1);
        CHECK_EQ_U(c.misses, 1);
        CHECK_EQ_U(f.zone, 0);
        CHECK_EQ_U(f.writes, 30);
    }
    /* after a drop nothing is claimed: whatever another writer did, no miss */
    {
        vcr_credit c;
        credit_init(&c, MARK);
        CHECK_EQ_U(vcr_cr_refill(&c, 31, 0), 1);
        vcr_cr_drop(&c);
        CHECK(vcr_cr_honest(&c, 0), "a dropped credit claims nothing");
    }
}

TEST(refill_with_zero_rebases_the_credit) {
    vcr_credit c, o;
    credit_init(&c, MARK);
    c.credit = 3;
    c.held = 7;
    CHECK_EQ_U(vcr_cr_refill(&c, 25, 0), 1);
    CHECK_EQ_U(c.credit, 15);                        /* 25 - 10 */
    CHECK_EQ_U(c.held, MARK);
    CHECK_EQ_U(c.entries, 0);                        /* nothing taken */
    CHECK_EQ_U(vcr_cr_refill(&c, 5, 0), 1);          /* below the mark: no credit at all */
    CHECK_EQ_U(c.credit, 0);
    /* ... and it claims what it READ, not the mark: the same FIFO read again
     * (the chip behind, nobody else writing) is honest, one entry fewer is a
     * write nobody charged. Old-buggy: held 10 with 5 empty - the very next
     * read reported a miss with no foreign writer */
    CHECK_EQ_U(c.held, 5);
    CHECK(vcr_cr_honest(&c, 5), "the same FIFO, read again: honest");
    CHECK(vcr_cr_honest(&c, 9), "drained a little: honest");
    CHECK(!vcr_cr_honest(&c, 4), "one entry fewer: a foreign write");
    credit_init(&o, MARK);
    CHECK_EQ_U(old_refill(&o, 5, 0), 1);
    CHECK_EQ_U(o.held, MARK);                        /* the old claim */
    CHECK(!vcr_cr_honest(&o, 5), "old-buggy: the same FIFO read again counted a miss");
    /* at or above the reserve the claim is the reserve, as before */
    CHECK_EQ_U(vcr_cr_refill(&c, 10, 0), 1);
    CHECK_EQ_U(c.held, MARK);
    CHECK_EQ_U(c.credit, 0);
    /* a failed refill changes nothing */
    c.credit = 4;
    CHECK_EQ_U(vcr_cr_refill(&c, 12, 3), 0);         /* 12 - 10 = 2 < 3 */
    CHECK_EQ_U(c.credit, 4);
    CHECK_EQ_U(c.held, MARK);
}

TEST(one_foreign_burst_on_a_slow_chip_is_one_miss) {
    /* VCR_FS_VERIFY, a chip that retires one entry per 7 accesses, and ONE
     * foreign burst that leaves 3 entries empty (another thread's LFB writes
     * while the call was preempted). The next vertex's checked read misses -
     * once: its zero take re-bases on the 3 it found. Old-buggy: the zero
     * take claimed the whole reserve (10) with 3 empty, so the first
     * write-take after it - its own checked read, 3 or 4 empty - counted the
     * SAME event again: 2 */
    unsigned old, t, want[2] = { 1, 2 };
    for (old = 0; old < 2; old++) {
        fifo f;
        vcr_credit c;
        fifo_init(&f, 7);
        credit_init(&c, MARK);
        g_old_refill = (int)old;
        for (t = 0; t < 30; t++)                     /* the chip busy: the credit at work */
            CHECK_EQ_U(new_vertex(&f, &c, 12, 1), 1);
        CHECK_EQ_U(c.misses, 0);
        f.used = DEPTH - 3;                          /* the burst: 3 empty */
        for (t = 0; t < 30; t++)
            CHECK_EQ_U(new_vertex(&f, &c, 12, 1), 1);
        CHECK_EQ_U(c.misses, want[old]);
        CHECK_EQ_U(f.overflow, 0);
    }
    g_old_refill = 0;
}

TEST(the_credit_runs_only_where_every_take_fits_above_the_reserve) {
    /* vcr_cr_fits: full >= reserve + VCR_CR_TAKE_MAX (VcrDd3dState's 12), so
     * the reserve is never cut for a take the emitters make. .124: 31, 10 */
    vcr_credit c;
    CHECK_EQ_U(VCR_CR_TAKE_MAX, 12);
    credit_init(&c, MARK);
    CHECK(vcr_cr_fits(&c), ".124: 31 >= 10 + 12");
    CHECK_EQ_U(vcr_cr_reserve_for(&c, VCR_CR_TAKE_MAX), MARK);   /* never cut */
    c.reserve = 19;
    CHECK(vcr_cr_fits(&c), "31 >= 19 + 12: the highest mark it runs with");
    c.reserve = 20;
    CHECK(!vcr_cr_fits(&c), "a mark of 20 cannot");
    c.reserve = 31;                                  /* a dead bus, a bad Diag\PciLowThresh */
    CHECK(!vcr_cr_fits(&c), "a mark of 31: refused, never cut");
    c.reserve = 15;                                  /* h5 Glide's cap for SST_PCI_LOWTHRESH */
    CHECK(vcr_cr_fits(&c), "Glide's highest mark still fits");
    /* a free count learned SHORT (the FIFO was not empty at the learn): the
     * old-buggy shape cut the reserve to full - 12 and spent entries below
     * the mark on the real 31-entry FIFO - refused now */
    c.reserve = MARK;
    c.full = 21;
    CHECK(!vcr_cr_fits(&c), "21 < 10 + 12: refused");
    CHECK_EQ_U(vcr_cr_reserve_for(&c, 12), 9);       /* what the old arming then spent down to */
    c.full = 16;
    CHECK(!vcr_cr_fits(&c), "16: refused");
    CHECK_EQ_U(vcr_cr_reserve_for(&c, 12), 4);
    {
        /* that cut on the real FIFO (31 entries, mark 10) with the chip held
         * up (it retires nothing meanwhile): VcrDd3dState's take of 12 on the
         * empty FIFO, its 12 writes, then the credit spent a write at a time.
         * Learned 21: the cut reserve 9 leaves 9 empty - one under the mark;
         * learned 16: reserve 4, and the writes meet the retry zone. The
         * arming refuses both. Learned right (31): never under the mark */
        static const unsigned learned[3] = { 16, 21, DEPTH }, left_want[3] = { 4, 9, MARK };
        unsigned k;
        for (k = 0; k < 3; k++) {
            fifo f;
            unsigned i;
            fifo_init(&f, 0);
            f.stall_after = 1;                       /* from the first write the chip retires nothing */
            credit_init(&c, MARK);
            c.full = learned[k];
            CHECK_EQ_U(take(&f, &c, 12, 0), 1);
            for (i = 0; i < 12; i++)
                fifo_write(&f);
            while (vcr_cr_charge(&c, 1))
                fifo_write(&f);
            CHECK_EQ_U(DEPTH - f.used, left_want[k]);
            CHECK_EQ_U(f.zone, k == 0 ? 5u : 0u);    /* learned 16: writes that met 9..5 empty */
        }
    }
    /* no reserve (bit 6): any FIFO of 12 or more */
    c.reserve = 0;
    c.full = 12;
    CHECK(vcr_cr_fits(&c), "no reserve, 12 entries");
    c.full = 11;
    CHECK(!vcr_cr_fits(&c), "no reserve, 11 entries");
}

TEST(a_moved_mark_must_be_read_again) {
    /* h5 Glide's hwcInitVideo rewrites pciInit0's mark at every grSstWinOpen
     * from SST_PCI_LOWTHRESH (capped at 15) and nothing restores it. A credit
     * still holding the boot mark (10) against a live 15, on a slow chip,
     * writes into the new retry zone (old-buggy: the reserve was read once
     * per PDEV); the reserve read again (15) never does. The header's part:
     * the stale mark - no credit, no claim, the re-read flagged */
    unsigned pass;
    for (pass = 0; pass < 2; pass++) {
        fifo f;
        vcr_credit c;
        unsigned t, v;
        fifo_init(&f, 4);
        f.mark = 15;                                 /* moved by a Glide session */
        credit_init(&c, pass ? 15 : MARK);           /* pass 1: the reserve re-read */
        for (t = 0; t < 300; t++)
            for (v = 0; v < 3; v++)
                CHECK_EQ_U(new_vertex(&f, &c, 15, 0), 1);
        if (pass)
            CHECK_EQ_U(f.zone, 0);
        else
            CHECK(f.zone > 0, "old-buggy: the boot mark kept against a moved one");
        CHECK_EQ_U(f.overflow, 0);
    }
    {
        vcr_credit c;
        credit_init(&c, MARK);
        c.credit = 9;
        c.held = MARK;
        vcr_cr_reserve_stale(&c);
        CHECK_EQ_U(c.credit, 0);
        CHECK_EQ_U(c.held, 0);
        CHECK_EQ_U(c.stale, 1);
        CHECK_EQ_U(c.reserve, MARK);                 /* the re-read is the caller's (vcrdd_2d.c) */
        CHECK(vcr_cr_honest(&c, 0), "a stale credit claims nothing");
        vcr_cr_drop(&c);
        CHECK_EQ_U(c.stale, 1);                      /* a plain drop does not clear it */
    }
}

TEST(charge_takes_only_what_is_there) {
    vcr_credit c;
    credit_init(&c, MARK);
    CHECK_EQ_U(vcr_cr_charge(&c, 1), 0);             /* a new PDEV: no credit, the first take reads */
    c.credit = 15;
    CHECK_EQ_U(vcr_cr_charge(&c, 15), 1);
    CHECK_EQ_U(c.credit, 0);
    CHECK_EQ_U(c.entries, 15);
    CHECK_EQ_U(vcr_cr_charge(&c, 1), 0);
    CHECK_EQ_U(c.entries, 15);
    CHECK_EQ_U(vcr_cr_charge(&c, 0), 1);             /* nothing asked: nothing taken */
}

MUNIT_MAIN("vcr-kmd PCI FIFO credit (vcr_fifocredit.h, D3DFastSetup bit 1)", {
    RUN(old_room_reads_three_per_triangle);
    RUN(credit_reads_per_triangle_with_the_reserve);
    RUN(the_vertex_diet_two_stage_reads_and_writes);
    RUN(credit_reads_without_reserve);
    RUN(a_slow_chip_never_meets_a_retried_write_on_the_credit_path);
    RUN(a_stalled_chip_gives_up_bounded);
    RUN(drop_forces_a_read);
    RUN(the_reserve_is_cut_so_every_take_is_reachable);
    RUN(verify_finds_a_foreign_writer);
    RUN(refill_with_zero_rebases_the_credit);
    RUN(one_foreign_burst_on_a_slow_chip_is_one_miss);
    RUN(the_credit_runs_only_where_every_take_fits_above_the_reserve);
    RUN(a_moved_mark_must_be_read_again);
    RUN(charge_takes_only_what_is_there);
})
