/* test_vcr_kmd_strip.c
 *
 * G49's strip and fan planner (voodoo-cleanroom/vcr-kmd/include/vcr_3dstrip.h,
 * design voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/designs/G49.md
 * section 4.1, 2026-12-23), from its TRUE source.
 *
 * It is checked against an INDEPENDENT model of the VSA-100 setup unit,
 * written here from the register semantics (spec 8.59/8.60, as 86Box
 * emulates them; design section 3.4): three PHYSICAL vertex slots with ages;
 * sBeginTriCMD fills all three with the vertex, resets the ages and the
 * ping-pong; each sDrawTriCMD stores into the next free slot, then - once
 * three are held - over the OLDEST slot in strip mode and the SECOND-OLDEST
 * in fan mode; every third vertex sets up the triangle in physical slot
 * order, culls it by its area sign (SM_CULL, SM_CULL_NEGATIVE, inverted
 * while the ping-pong is odd) and toggles the ping-pong. The planner was
 * written against the age-ordered model; this is the other one.
 *
 * Every step the planner makes is sent to the model chip, and every
 * triangle the chip forms must carry its Direct3D triangle's vertex SET and
 * - culling on, CW or CCW - be drawn or culled exactly as Direct3D draws or
 * culls it. Today's walk is the reference for the old values: every
 * triangle three vertices (vertex + sBeginTriCMD, two vertex +
 * sDrawTriCMD), the fan bit never touched. Lists include the vendor's two
 * continuation patterns, whose fan rule the design states (section 3.2:
 * "strip" = (prevC, prevB, n), "fan" = (prevA, prevC, n), fan bit = the
 * detected type equals the last one; section 3.4: the slots hold the
 * previous triangle as sent after a START) - re-implemented here from that
 * description, not from any vendor source.
 *
 * And the y sort (part B's tie rule, the review of 2026-12-24): the model
 * also sets each triangle up from its vertices sorted by y, a tie putting
 * the HIGHER physical slot first - what 86Box's voodoo_setup.c does, pinned
 * below on all 13 weak orderings of three y's. A triangle's start values
 * and gradients come from that (A, B, C), so with the y keys the planner
 * must give every triangle the (A, B, C) the three-vertex stream gives it;
 * without them (the census's shadow) it does not, on tied rows, and the
 * tests say so. And every tie START is one that sort needed.
 *
 * And the continuation guard's threshold (vcr_strip_big, section 4.2, G49
 * part A 2026-12-24): decided on an IEEE single's bits, checked here against
 * the host's own float compare - every edge and 2^24 random words - with the
 * naive compares it must not be (a signed compare, the vendor's positive-only
 * 257) shown to get it wrong. Part A's register streams themselves are
 * checked by tests/python/test_vcr_kmd_strip_a.py.
 */
#include "munit.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

/* a planner that loops would hang the suite: fail it instead */
__attribute__((constructor)) static void hang_guard(void) { alarm(120); }
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_3dstrip.h"
#include "../../voodoo-cleanroom/vcr-kmd/include/vcr_3dregs.h"   /* SM_FAN, SM_CULL, ... */

/* ---- the setup unit's mode bits, from the spec (8.59): bit 16 fan, 17 cull,
 * 18 cull sign, 19 no ping-pong ---------------------------------------------- */
#define M_FAN       (1u << 16)
#define M_CULL      (1u << 17)
#define M_NEG       (1u << 18)
#define M_NOPP      (1u << 19)

static unsigned rng = 0x9e3779b9u;
static unsigned rnd(void)                   /* xorshift32: the same run every time */
{
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

/* ---- vertices: integer screen positions, y down ------------------------------------- */
#define MAXV 8192
static long long VX[MAXV], VY[MAXV];
static float VF[MAXV];          /* the y the setup unit sorts on (sVy): VY, or -0, or a NaN */

static void random_positions(unsigned nv)
{
    unsigned i;
    for (i = 0; i < nv; i++) {
        VX[i] = (long long)(rnd() % 2001) - 1000;
        VY[i] = (long long)(rnd() % 2001) - 1000;
        VF[i] = (float)VY[i];
    }
}

/* positions on few y's - rows, as a terrain's or a HUD's - so two vertices of
 * a triangle often share one; a 0 is -0 half the time (the sort calls them
 * equal) and one vertex in `nan_in` (0: none) has a NaN y for the sort */
static void tied_positions(unsigned nv, unsigned rows, unsigned nan_in)
{
    unsigned i;
    for (i = 0; i < nv; i++) {
        VX[i] = (long long)(rnd() % 2001) - 1000;
        VY[i] = (long long)(rnd() % rows) * 37 - 37;
        VF[i] = VY[i] == 0 && (rnd() & 1) ? -0.0f : (float)VY[i];
        if (nan_in && rnd() % nan_in == 0)
            VF[i] = NAN;
    }
}

static unsigned ykey(unsigned v)                    /* the sVy word the planner is given */
{
    unsigned u;
    memcpy(&u, &VF[v], sizeof u);
    return u;
}

/* (x1-x0)(y2-y0) - (x2-x0)(y1-y0): positive is clockwise on screen (G49 3.5) */
static long long area3(unsigned a, unsigned b, unsigned c)
{
    return (VX[b] - VX[a]) * (VY[c] - VY[a]) - (VX[c] - VX[a]) * (VY[b] - VY[a]);
}

/* Direct3D's cull modes, and what the HAL's compute_regs makes of them */
enum { CULL_NONE, CULL_CW, CULL_CCW };
static unsigned mode_of(int cull)
{
    return cull == CULL_CCW ? M_CULL | M_NEG : cull == CULL_CW ? M_CULL : 0u;
}

/* does Direct3D draw this triangle (D3D order): zero area never, CW culls
 * the clockwise ones, CCW (the default) the counterclockwise ones */
static int d3d_draws(int cull, unsigned a, unsigned b, unsigned c)
{
    long long ar = area3(a, b, c);
    if (ar == 0)
        return 0;
    if (cull == CULL_CW)
        return ar < 0;
    if (cull == CULL_CCW)
        return ar > 0;
    return 1;
}

/* ---- the independent model of the setup unit -------------------------------------- */
typedef struct chip {
    unsigned mode;                  /* sSetupMode's bits 16-19 */
    unsigned slot[3], age[3], next_age, held, pingpong;
    unsigned verts, mode_writes, tris;
    int      formed;                /* the last vertex formed a triangle: */
    unsigned ft[3];                 /*   its physical slots */
    int      fdrawn;                /*   and whether it was drawn */
    unsigned fpp;                   /*   the ping-pong it was set up with */
    unsigned fs[3];                 /*   its vertices as the y sort takes them: (A, B, C) */
    unsigned fl[3];                 /*   the same with a tie's LOWER slot first */
} chip;

/* the y sort: the physical slots by y ascending, a tie the higher slot
 * first (hi = 1) or the lower (hi = 0). A stable insertion sort with a
 * strict compare - so a NaN, which compares false both ways, moves nothing */
static void y_sort(const float y[3], int hi, unsigned o[3])
{
    unsigned i, j, t;
    for (i = 0; i < 3; i++)
        o[i] = hi ? 2 - i : i;
    for (i = 1; i < 3; i++)
        for (j = i; j > 0 && y[o[j]] < y[o[j - 1]]; j--) {
            t = o[j];
            o[j] = o[j - 1];
            o[j - 1] = t;
        }
}

static void chip_reset(chip *m, unsigned mode)
{
    memset(m, 0, sizeof *m);
    m->mode = mode;
}

static void chip_mode(chip *m, unsigned fan)            /* an sSetupMode write */
{
    m->mode = (m->mode & ~M_FAN) | (fan ? M_FAN : 0u);
    m->mode_writes++;
}

static void chip_setup(chip *m)                         /* the third vertex: set it up */
{
    long long ar = area3(m->slot[0], m->slot[1], m->slot[2]);
    int drawn = ar != 0;
    if (drawn && (m->mode & M_CULL)) {
        int neg = (m->mode & M_NEG) != 0;
        if (!(m->mode & M_NOPP) && m->pingpong)
            neg = !neg;
        if (neg ? ar < 0 : ar > 0)
            drawn = 0;
    }
    m->formed = 1;
    memcpy(m->ft, m->slot, sizeof m->ft);
    m->fdrawn = drawn;
    m->fpp = m->pingpong;
    {
        float y[3];
        unsigned o[3], i;
        for (i = 0; i < 3; i++)
            y[i] = VF[m->slot[i]];
        y_sort(y, 1, o);
        for (i = 0; i < 3; i++)
            m->fs[i] = m->slot[o[i]];
        y_sort(y, 0, o);
        for (i = 0; i < 3; i++)
            m->fl[i] = m->slot[o[i]];
    }
    m->pingpong = !m->pingpong;
    m->tris++;
}

static void chip_begin(chip *m, unsigned v)             /* the vertex, then sBeginTriCMD */
{
    m->slot[0] = m->slot[1] = m->slot[2] = v;
    m->next_age = 0;
    m->age[0] = m->next_age++;
    m->held = 1;
    m->pingpong = 0;
    m->formed = 0;
    m->verts++;
}

static void chip_draw(chip *m, unsigned v)              /* the vertex, then sDrawTriCMD */
{
    unsigned k, i, lo = 0, mid = 0;
    m->formed = 0;
    m->verts++;
    if (m->next_age < 3) {
        k = m->next_age;
    } else {
        for (i = 1; i < 3; i++)                         /* the oldest slot */
            if (m->age[i] < m->age[lo])
                lo = i;
        for (i = 0; i < 3; i++)                         /* the second-oldest: the median age */
            if (i != lo && (mid == lo || m->age[i] < m->age[mid]))
                mid = i;
        k = (m->mode & M_FAN) ? mid : lo;
    }
    m->slot[k] = v;
    m->age[k] = m->next_age++;
    if (++m->held == 3) {
        chip_setup(m);
        m->held = 2;
    }
}

/* one planner step onto the chip */
static void send(chip *m, const vcr_strip_step *o)
{
    if (o->set_mode)
        chip_mode(m, o->fan);
    if (o->kind == VCR_ST_START) {
        chip_begin(m, o->v[0]);
        chip_draw(m, o->v[1]);
        chip_draw(m, o->v[2]);
    } else {
        chip_draw(m, o->v[0]);
    }
}

/* today's walk: tri() -> VcrDd3dTriangle, three vertices, the fan bit untouched */
static void send_old(chip *m, unsigned a, unsigned b, unsigned c)
{
    chip_begin(m, a);
    chip_draw(m, b);
    chip_draw(m, c);
}

/* the planner's picture of the chip is the chip: after a step its slots
 * (a,b,c) hold the triangle the chip just formed, and its parity is the
 * chip's sign inversion for that triangle taken in (a,b,c) order - the
 * ping-pong the chip used, times the parity of the permutation from the
 * chip's physical slots to the planner's ages. 1 when they agree; a
 * triangle with a repeated index has no order to compare (its set is
 * checked by formed_is) */
static int planner_is_chip(const vcr_strip *s, const chip *m)
{
    unsigned i, j, inv = 0, pos[3];
    const unsigned age[3] = { s->a, s->b, s->c };
    if (!m->formed)
        return 0;
    /* the slot each age is in (pa pb pc, for part B's tie rule): the chip's */
    if (s->pa > 2 || s->pb > 2 || s->pc > 2 || s->pa == s->pb || s->pb == s->pc ||
        s->pa == s->pc || m->slot[s->pa] != s->a || m->slot[s->pb] != s->b ||
        m->slot[s->pc] != s->c)
        return 0;
    if (m->ft[0] == m->ft[1] || m->ft[1] == m->ft[2] || m->ft[0] == m->ft[2])
        return 1;
    for (i = 0; i < 3; i++) {
        for (j = 0; j < 3 && m->ft[j] != age[i]; j++)
            ;
        if (j == 3)
            return 0;                               /* the slots are not the chip's set */
        pos[i] = j;
    }
    for (i = 0; i < 3; i++)
        for (j = i + 1; j < 3; j++)
            inv += pos[i] > pos[j];
    return ((inv & 1) ^ m->fpp) == s->odd;
}

static void sort3(unsigned *v)
{
    unsigned t;
    if (v[0] > v[1]) { t = v[0]; v[0] = v[1]; v[1] = t; }
    if (v[1] > v[2]) { t = v[1]; v[1] = v[2]; v[2] = t; }
    if (v[0] > v[1]) { t = v[0]; v[0] = v[1]; v[1] = t; }
}

/* the triangle the chip just formed is the Direct3D one: the same vertex
 * set, drawn or culled as Direct3D draws or culls it. 0 on a mismatch */
static int formed_is(const chip *m, int cull, unsigned a, unsigned b, unsigned c)
{
    unsigned want[3], got[3];
    if (!m->formed)
        return 0;
    want[0] = a; want[1] = b; want[2] = c;
    memcpy(got, m->ft, sizeof got);
    sort3(want);
    sort3(got);
    if (memcmp(want, got, sizeof want))
        return 0;
    return m->fdrawn == d3d_draws(cull, a, b, c);
}

/* ---- Direct3D primitives ---------------------------------------------------------- */
/* triangle k of a strip (fan 0) or fan (1) over the vertex ids v[]: the walk's own
 * expansion (vcrdd_d3d.c walk(): a strip's odd triangle keeps the winding) */
static void d3d_tri(int fan, const unsigned *v, unsigned k, unsigned *t)
{
    if (fan) {
        t[0] = v[0]; t[1] = v[k + 1]; t[2] = v[k + 2];
    } else if (k & 1) {
        t[0] = v[k + 1]; t[1] = v[k]; t[2] = v[k + 2];
    } else {
        t[0] = v[k]; t[1] = v[k + 1]; t[2] = v[k + 2];
    }
}

/* an explicit primitive through part A and through today's walk, on two
 * chips: every triangle checked; returns the planner's vertex count */
static unsigned run_seq(int fan, const unsigned *v, unsigned n, int cull, unsigned *old_verts,
                        unsigned *mode_writes, int *bad)
{
    vcr_strip s;
    vcr_strip_step o;
    chip m, old;
    unsigned k, t[3];
    chip_reset(&m, mode_of(cull));
    chip_reset(&old, mode_of(cull));
    vcr_strip_open(&s);
    for (k = 0; k < n; k++) {
        d3d_tri(fan, v, k, t);
        vcr_strip_seq(&s, (unsigned)fan, k, t[0], t[1], t[2], &o);
        send(&m, &o);
        if (!formed_is(&m, cull, t[0], t[1], t[2]) || !planner_is_chip(&s, &m))
            (*bad)++;
        send_old(&old, t[0], t[1], t[2]);
        if (!formed_is(&old, cull, t[0], t[1], t[2]))
            (*bad)++;
    }
    if (vcr_strip_close(&s))
        chip_mode(&m, 0);
    if (m.mode & M_FAN)
        (*bad)++;                                   /* the 4.3 invariant: fan 0 after a primitive */
    if (old.mode_writes)
        (*bad)++;
    *old_verts = old.verts;
    *mode_writes = m.mode_writes;
    return m.verts;
}

/* a list through part B: every triangle checked; returns the vertex count.
 * ykeys: the planner gets each triangle's three sVy words (strip_b), or none
 * (the census's shadow). Either way each triangle the chip forms is set up
 * from the (A, B, C) the y sort takes - compared with the three-vertex
 * stream's (sort_diff: a tie the higher slot first, as 86Box; sort_diff_low:
 * the lower first) - and every tie START is checked to be one the sort
 * needed: the continuation it refused would have taken another (A, B, C)
 * (tie_unneeded counts the others; a NaN key is a START by rule, tie_nan) */
typedef struct list_run {
    unsigned verts, starts, conts, mode_writes, cull_starts, repeats, bad;
    unsigned ties, tie_nan, tie_unneeded, sort_diff, sort_diff_low;
} list_run;

static int y_nan(unsigned a, unsigned b, unsigned c)
{
    return isnan(VF[a]) || isnan(VF[b]) || isnan(VF[c]);
}

static void run_list_y(const unsigned (*t)[3], unsigned n, int cull, int ykeys, list_run *r)
{
    vcr_strip s, pre;
    vcr_strip_step o, o2;
    chip m, old, mpre;
    unsigned i, y[3];
    memset(r, 0, sizeof *r);
    chip_reset(&m, mode_of(cull));
    chip_reset(&old, mode_of(cull));
    vcr_strip_open(&s);
    for (i = 0; i < n; i++) {
        y[0] = ykey(t[i][0]);
        y[1] = ykey(t[i][1]);
        y[2] = ykey(t[i][2]);
        pre = s;
        mpre = m;
        vcr_strip_tri(&s, t[i][0], t[i][1], t[i][2], cull != CULL_NONE, ykeys ? y : NULL, &o);
        send(&m, &o);
        send_old(&old, t[i][0], t[i][1], t[i][2]);
        if (!formed_is(&m, cull, t[i][0], t[i][1], t[i][2]))
            r->bad++;
        if (o.why != VCR_ST_WHY_REPEAT && !planner_is_chip(&s, &m))
            r->bad++;                               /* a repeat closes the strip: no slots */
        r->sort_diff += memcmp(m.fs, old.fs, sizeof m.fs) != 0;
        r->sort_diff_low += memcmp(m.fl, old.fl, sizeof m.fl) != 0;
        if (o.why == VCR_ST_WHY_TIE) {
            /* the step without the keys: the continuation the rule refused */
            r->ties++;
            vcr_strip_tri(&pre, t[i][0], t[i][1], t[i][2], cull != CULL_NONE, NULL, &o2);
            if (!ykeys || o2.kind != VCR_ST_CONT) {
                r->bad++;
            } else if (y_nan(t[i][0], t[i][1], t[i][2])) {
                r->tie_nan++;
            } else {
                send(&mpre, &o2);
                r->tie_unneeded += !memcmp(mpre.fs, old.fs, sizeof mpre.fs);
            }
        }
        if (o.kind == VCR_ST_START) {
            r->starts++;
            r->cull_starts += o.why == VCR_ST_WHY_CULL;
            r->repeats += o.why == VCR_ST_WHY_REPEAT;
        } else {
            r->conts++;
        }
    }
    if (vcr_strip_close(&s))
        chip_mode(&m, 0);
    if (m.mode & M_FAN)
        r->bad++;
    r->verts = m.verts;
    r->mode_writes = m.mode_writes;
}

static void run_list(const unsigned (*t)[3], unsigned n, int cull, list_run *r)
{
    run_list_y(t, n, cull, 0, r);
}

static void rotate(unsigned *t, unsigned by)        /* keeps the winding */
{
    unsigned a = t[0], b = t[1], c = t[2];
    if (by % 3 == 1) { t[0] = b; t[1] = c; t[2] = a; }
    if (by % 3 == 2) { t[0] = c; t[1] = a; t[2] = b; }
}

/* ---- the tests -------------------------------------------------------------------- */

TEST(the_model_uses_the_setup_units_bits) {
    /* the model's bits are the spec's; the HAL's names agree (vcr_3dregs.h) */
    CHECK_EQ_U(M_FAN, SM_FAN);
    CHECK_EQ_U(M_CULL, SM_CULL);
    CHECK_EQ_U(M_NEG, SM_CULL_NEGATIVE);
    CHECK_EQ_U(M_NOPP, SM_NO_PINGPONG);
    /* and the HAL's cull mapping (compute_regs): CCW the default, culls negative areas */
    VX[0] = 0; VY[0] = 0; VX[1] = 10; VY[1] = 0; VX[2] = 0; VY[2] = 10;     /* clockwise */
    CHECK(area3(0, 1, 2) > 0, "y down: (0,0) (10,0) (0,10) is clockwise");
    CHECK(d3d_draws(CULL_CCW, 0, 1, 2) && !d3d_draws(CULL_CW, 0, 1, 2), "CCW keeps it, CW culls it");
    CHECK(!d3d_draws(CULL_CCW, 0, 2, 1) && d3d_draws(CULL_CW, 0, 2, 1), "and the reverse");
    CHECK_EQ_U(VCR_ST_START, 1u);
    CHECK_EQ_U(VCR_ST_CONT, 2u);
    CHECK_EQ_U(VCR_ST_NONE, 0xffffffffu);
}

TEST(explicit_strip_sends_n_plus_2_vertices_the_old_walk_sent_3n) {
    unsigned v[302], n, k, fan, verts, old, modes;
    int bad = 0;
    for (k = 0; k < 302; k++)
        v[k] = k;
    random_positions(302);
    for (fan = 0; fan < 2; fan++)
        for (n = 1; n <= 300; n++) {
            verts = run_seq((int)fan, v, n, CULL_NONE, &old, &modes, &bad);
            CHECK_EQ_U(verts, n + 2);                   /* new: n + 2 */
            CHECK_EQ_U(old, 3 * n);                     /* old: 3n - today's walk */
            CHECK_EQ_U(modes, fan ? 2u : 0u);           /* a fan: set, then the restore */
        }
    CHECK_EQ_I(bad, 0);
    /* the d3dprobe quad (two triangles, a 4-vertex strip): 4 against 6 */
    verts = run_seq(0, v, 2, CULL_CCW, &old, &modes, &bad);
    CHECK_EQ_U(verts, 4u);
    CHECK_EQ_U(old, 6u);
    CHECK_EQ_I(bad, 0);
    /* the steps themselves: k = 0 START in D3D order, k >= 1 CONT with v_{k+2} */
    {
        vcr_strip s;
        vcr_strip_step o;
        unsigned t[3];
        for (fan = 0; fan < 2; fan++) {
            vcr_strip_open(&s);
            for (k = 0; k < 9; k++) {
                d3d_tri((int)fan, v, k, t);
                vcr_strip_seq(&s, fan, k, t[0], t[1], t[2], &o);
                if (k == 0) {
                    CHECK_EQ_U(o.kind, VCR_ST_START);
                    CHECK_EQ_U(o.why, VCR_ST_WHY_OPEN);
                    CHECK(o.v[0] == v[0] && o.v[1] == v[1] && o.v[2] == v[2], "D3D order");
                    CHECK_EQ_U(o.set_mode, fan);        /* a fan sets the bit on its first step */
                } else {
                    CHECK_EQ_U(o.kind, VCR_ST_CONT);
                    CHECK_EQ_U(o.v[0], v[k + 2]);
                    CHECK_EQ_U(o.set_mode, 0u);
                    CHECK_EQ_U(o.why, VCR_ST_WHY_CONT);
                }
                CHECK_EQ_U(o.fan, fan);
            }
            CHECK_EQ_U(vcr_strip_close(&s), fan);
        }
    }
}

TEST(every_strip_and_fan_triangle_reaches_the_chip_with_its_d3d_vertices) {
    /* indexed primitives with stitches: repeated indices make degenerate
     * triangles, which are ordinary continuations (and draw nothing on
     * either path) */
    unsigned v[200], round, n, k, fan, old, modes, verts;
    int bad = 0;
    random_positions(64);
    for (round = 0; round < 3000; round++) {
        n = 1 + rnd() % 150;
        fan = rnd() & 1;
        for (k = 0; k < n + 2; k++)
            v[k] = (rnd() % 8 == 0 && k) ? v[k - 1] : rnd() % 64;     /* one in 8 repeats */
        verts = run_seq((int)fan, v, n, (int)(rnd() % 3), &old, &modes, &bad);
        CHECK_EQ_U(verts, n + 2);
        CHECK_EQ_U(old, 3 * n);
    }
    CHECK_EQ_I(bad, 0);
}

TEST(the_chip_culls_exactly_what_d3d_culls) {
    /* 2,000 random layouts x {NONE, CW, CCW} x {strip, fan, autostripped list} */
    static unsigned t[400][3];
    unsigned v[202], layout, cull, n, k, old, modes;
    int bad = 0;
    list_run r;
    for (layout = 0; layout < 2000; layout++) {
        random_positions(202);
        n = 1 + rnd() % 200;
        for (k = 0; k < n + 2; k++)
            v[k] = k;
        for (cull = CULL_NONE; cull <= CULL_CCW; cull++) {
            run_seq(0, v, n, (int)cull, &old, &modes, &bad);
            run_seq(1, v, n, (int)cull, &old, &modes, &bad);
            /* the same strip, then the same fan, as one list in D3D order:
             * each triangle rotated at random, one in 16 wound the other way */
            for (k = 0; k < n; k++) {
                d3d_tri(0, v, k, t[k]);
                d3d_tri(1, v, k, t[n + k]);
            }
            for (k = 0; k < 2 * n; k++) {
                rotate(t[k], rnd());
                if (rnd() % 16 == 0) {
                    unsigned x = t[k][0];
                    t[k][0] = t[k][1];
                    t[k][1] = x;
                }
            }
            run_list((const unsigned (*)[3])t, 2 * n, (int)cull, &r);
            bad += (int)r.bad;
            if (cull == CULL_NONE)
                CHECK_EQ_U(r.cull_starts, 0u);
        }
    }
    CHECK_EQ_I(bad, 0);
}

TEST(a_fan_sets_the_fan_bit_once_and_gives_it_back) {
    vcr_strip s;
    vcr_strip_step o;
    unsigned v[40], t[3], k, sets;
    for (k = 0; k < 40; k++)
        v[k] = k;
    /* a strip: no mode write at all, nothing to restore */
    vcr_strip_open(&s);
    for (k = sets = 0; k < 38; k++) {
        d3d_tri(0, v, k, t);
        vcr_strip_seq(&s, 0, k, t[0], t[1], t[2], &o);
        sets += o.set_mode;
    }
    CHECK_EQ_U(sets, 0u);
    CHECK_EQ_U(vcr_strip_close(&s), 0u);
    /* a fan: one at its first step, one restore at the close */
    vcr_strip_open(&s);
    for (k = sets = 0; k < 38; k++) {
        d3d_tri(1, v, k, t);
        vcr_strip_seq(&s, 1, k, t[0], t[1], t[2], &o);
        sets += o.set_mode;
        CHECK_EQ_U(o.set_mode, k == 0 ? 1u : 0u);
    }
    CHECK_EQ_U(sets, 1u);
    CHECK_EQ_U(s.fan, 1u);
    CHECK_EQ_U(vcr_strip_close(&s), 1u);
    /* and the close opens it again: fan 0, nothing to restore twice */
    CHECK_EQ_U(s.fan, 0u);
    CHECK_EQ_U(s.c, VCR_ST_NONE);
    CHECK_EQ_U(vcr_strip_close(&s), 0u);
    /* a fan that drew nothing never set the bit: nothing to restore */
    vcr_strip_open(&s);
    CHECK_EQ_U(vcr_strip_close(&s), 0u);
    /* old: the walk never writes sSetupMode inside a primitive - 0 writes */
    {
        chip old;
        chip_reset(&old, M_CULL | M_NEG);
        for (k = 0; k < 38; k++) {
            d3d_tri(1, v, k, t);
            send_old(&old, t[0], t[1], t[2]);
        }
        CHECK_EQ_U(old.mode_writes, 0u);
        CHECK_EQ_U(old.verts, 3u * 38u);
    }
}

TEST(autostrip_continues_a_shared_edge_in_any_rotation) {
    static unsigned t[600][3];
    unsigned v[302], n, k, cull;
    list_run r;
    for (k = 0; k < 302; k++)
        v[k] = k;
    random_positions(302);
    for (cull = CULL_NONE; cull <= CULL_CCW; cull++)
        for (n = 1; n <= 300; n += 7) {
            /* a strip as a list (D3D order: the walk's odd swap), every
             * continuation triangle rotated at random. The FIRST is sent as it
             * stands - a START holds the triangle as sent, and the planner has no
             * lookahead (4.1), so its rotation decides which edge the next one
             * may continue on: that case is checked below */
            for (k = 0; k < n; k++) {
                d3d_tri(0, v, k, t[k]);
                if (k)
                    rotate(t[k], rnd());
            }
            run_list((const unsigned (*)[3])t, n, (int)cull, &r);
            CHECK_EQ_U(r.bad, 0u);
            CHECK_EQ_U(r.verts, n + 2);                 /* new: n + 2; old: 3n */
            CHECK(3 * n >= r.verts, "never more than the old walk");
            CHECK_EQ_U(r.starts, 1u);
            CHECK_EQ_U(r.mode_writes, 0u);              /* strip updates only: the bit never moves */
            /* a fan as a list: the bit is set at the first continuation, put back at the close */
            for (k = 0; k < n; k++) {
                d3d_tri(1, v, k, t[k]);
                if (k)
                    rotate(t[k], rnd());
            }
            run_list((const unsigned (*)[3])t, n, (int)cull, &r);
            CHECK_EQ_U(r.bad, 0u);
            CHECK_EQ_U(r.verts, n + 2);
            CHECK_EQ_U(r.starts, 1u);
            CHECK_EQ_U(r.mode_writes, n > 1 ? 2u : 0u);
            /* the first triangle rotated as well: still every triangle right, never
             * more than the old walk - it may cost a START (the slots hold the
             * rotation sent) and a fan bit for a strip */
            for (k = 0; k < n; k++) {
                d3d_tri(0, v, k, t[k]);
                rotate(t[k], rnd());
            }
            run_list((const unsigned (*)[3])t, n, (int)cull, &r);
            CHECK_EQ_U(r.bad, 0u);
            CHECK(r.verts <= 3 * n && r.verts >= n + 2, "between n + 2 and the old 3n");
        }
    /* a strip, then a fan from its last two vertices, then a strip again: a mode
     * write only where the update changes kind (and the restore) */
    {
        unsigned m = 0;
        /* strip 0..5 over v0..v7 (6 triangles) */
        for (k = 0; k < 6; k++)
            d3d_tri(0, v, k, t[m++]);
        /* the last strip triangle is (v6, v5, v7); a fan around v5, wound with it
         * (each shared edge traversed the other way): (v7, v5, v8) (v8, v5, v9) */
        t[m][0] = 7; t[m][1] = 5; t[m][2] = 8; m++;
        t[m][0] = 8; t[m][1] = 5; t[m][2] = 9; m++;
        run_list((const unsigned (*)[3])t, m, CULL_CCW, &r);
        CHECK_EQ_U(r.bad, 0u);
        CHECK_EQ_U(r.starts, 1u);
        CHECK_EQ_U(r.verts, m + 2);
        CHECK_EQ_U(r.mode_writes, 2u);                  /* fan on once, then the restore */
    }
}

TEST(autostrip_restarts_where_it_must) {
    vcr_strip s;
    vcr_strip_step o;
    random_positions(64);
    /* the first triangle: no strip open */
    vcr_strip_open(&s);
    vcr_strip_tri(&s, 0, 1, 2, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_OPEN, "first");
    CHECK(o.v[0] == 0 && o.v[1] == 1 && o.v[2] == 2 && !o.set_mode, "as sent, no mode write");
    /* a jump: no shared vertex */
    vcr_strip_tri(&s, 10, 11, 12, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_EDGE, "jump");
    /* a shared edge without the newest vertex (a,b): the chip cannot keep it */
    vcr_strip_tri(&s, 11, 10, 13, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_EDGE, "(a,b) never kept");
    /* one shared vertex only (two new) */
    vcr_strip_tri(&s, 13, 20, 21, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_EDGE, "two new");
    /* the same triangle again (none new) */
    vcr_strip_tri(&s, 20, 21, 13, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_EDGE, "none new");
    /* a shared edge with the newest (the slots hold 20 21 13): continues */
    vcr_strip_tri(&s, 21, 13, 22, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_CONT && o.v[0] == 22, "continues");
    /* a repeated index: START, and it closes the strip - its neighbour starts
     * too. In each of the three positions, culling off and on: the slots hold
     * (21,13,22), and every one of these repeats the newest slot, 22, beside a
     * new 23. Counted twice, the repeated 22 passes the "exactly one vertex
     * new" test, so without its clause of the rule the planner would continue
     * a fan the chip draws as (21,22,23) - a triangle Direct3D never sent */
    {
        static const unsigned rep[3][3] = { { 22, 22, 23 }, { 23, 22, 22 }, { 22, 23, 22 } };
        const vcr_strip held = s;
        unsigned j, cull;
        CHECK(held.a == 21 && held.b == 13 && held.c == 22, "the slots the repeats meet");
        for (cull = 0; cull < 2; cull++)
            for (j = 0; j < 3; j++) {
                s = held;
                vcr_strip_tri(&s, rep[j][0], rep[j][1], rep[j][2], cull, NULL, &o);
                CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_REPEAT, "repeated index");
                CHECK(o.v[0] == rep[j][0] && o.v[1] == rep[j][1] && o.v[2] == rep[j][2], "as sent");
                CHECK_EQ_U(s.c, VCR_ST_NONE);
            }
    }
    vcr_strip_tri(&s, 22, 23, 24, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_OPEN, "a degenerate never seeds one");
    /* an out-of-range triangle skipped (today's tri() drops it): break, then START */
    vcr_strip_tri(&s, 24, 23, 25, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_CONT, "continues before the skip");
    vcr_strip_break(&s);
    vcr_strip_tri(&s, 25, 23, 26, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_OPEN, "after the skip");
    /* single: every triangle a START */
    s.single = 1;
    vcr_strip_tri(&s, 26, 23, 27, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_SINGLE, "single");
    /* an inconsistently wound pair: (0,1,2) then (1,2,3) traverses 1->2 twice.
     * Culling on: START (the chip would cull the wrong one); off: CONT */
    vcr_strip_open(&s);
    vcr_strip_tri(&s, 0, 1, 2, 1, NULL, &o);
    vcr_strip_tri(&s, 1, 2, 3, 1, NULL, &o);
    CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_CULL, "wound against, culling on");
    vcr_strip_open(&s);
    vcr_strip_tri(&s, 0, 1, 2, 0, NULL, &o);
    vcr_strip_tri(&s, 1, 2, 3, 0, NULL, &o);
    CHECK(o.kind == VCR_ST_CONT, "wound against, culling off: the set is all that matters");
    /* the same through the model chip, culling on, so the claim is the chip's */
    {
        static const unsigned t[4][3] = { { 0, 1, 2 }, { 1, 2, 3 }, { 2, 1, 3 }, { 3, 1, 4 } };
        list_run r;
        int cull;
        for (cull = CULL_NONE; cull <= CULL_CCW; cull++) {
            run_list(t, 4, cull, &r);
            CHECK_EQ_U(r.bad, 0u);
            CHECK_EQ_U(r.cull_starts, cull == CULL_NONE ? 0u : 1u);
        }
    }
    /* part A after a skipped triangle: START, then single to the end - and the
     * chip still gets every remaining triangle right */
    {
        unsigned v[30], k, t[3], verts = 0;
        chip m;
        for (k = 0; k < 30; k++)
            v[k] = k;
        random_positions(30);
        chip_reset(&m, M_CULL | M_NEG);
        vcr_strip_open(&s);
        for (k = 0; k < 28; k++) {
            d3d_tri(0, v, k, t);
            if (k == 5) {                               /* never reached the chip */
                vcr_strip_break(&s);
                continue;
            }
            vcr_strip_seq(&s, 0, k, t[0], t[1], t[2], &o);
            if (k == 6)
                CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_OPEN, "after the break");
            if (k > 6)
                CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_SINGLE, "single after it");
            send(&m, &o);
            CHECK(formed_is(&m, CULL_CCW, t[0], t[1], t[2]), "the chip's triangle");
            verts += o.kind == VCR_ST_START ? 3 : 1;
        }
        CHECK_EQ_U(verts, (5 + 2) + 3 * 22);           /* 0-4 continued, 6-27 three each */
        CHECK_EQ_U(verts, m.verts);
    }
}

TEST(a_start_leaves_the_fan_bit_as_it_is) {
    /* "After any START ... the fan bit is left as it is" (vcr_3dstrip.h): a
     * START draws the same triangle in either mode - the chip sets up its first
     * three vertices into free slots - so no START writes sSetupMode, and the
     * fan that resumes after it needs no write either. Every kind of START,
     * met in the middle of a fan; the picture would not show a wrong fan bit
     * on a START, only the mode-write counts (513 what 46, 47) would. Old: the
     * walk never writes sSetupMode at all */
    static const struct {
        const char *what;
        unsigned cull, single, brk, n;      /* culling, single set, a break first, steps */
        unsigned t[3][3];                   /* the START, then what follows it */
        unsigned kind[3], why[3];
    } cs[] = {
        { "a jump (no shared vertex)", 0, 0, 0, 2, { { 10, 11, 12 }, { 10, 12, 13 } },
          { VCR_ST_START, VCR_ST_CONT }, { VCR_ST_WHY_EDGE, VCR_ST_WHY_CONT } },
        { "a shared edge without the newest slot", 0, 0, 0, 2, { { 2, 0, 10 }, { 2, 10, 11 } },
          { VCR_ST_START, VCR_ST_CONT }, { VCR_ST_WHY_EDGE, VCR_ST_WHY_CONT } },
        { "a strip continuation wound against the slots", 1, 0, 0, 2,
          { { 2, 3, 10 }, { 2, 10, 11 } },
          { VCR_ST_START, VCR_ST_CONT }, { VCR_ST_WHY_CULL, VCR_ST_WHY_CONT } },
        { "a fan continuation wound against the slots", 1, 0, 0, 2, { { 3, 0, 4 }, { 3, 4, 5 } },
          { VCR_ST_START, VCR_ST_CONT }, { VCR_ST_WHY_CULL, VCR_ST_WHY_CONT } },
        { "a repeated index, then the strip it closed", 0, 0, 0, 3,
          { { 3, 3, 4 }, { 3, 4, 5 }, { 3, 5, 6 } }, { VCR_ST_START, VCR_ST_START, VCR_ST_CONT },
          { VCR_ST_WHY_REPEAT, VCR_ST_WHY_OPEN, VCR_ST_WHY_CONT } },
        { "a break (a skipped triangle)", 0, 0, 1, 2, { { 0, 3, 4 }, { 0, 4, 5 } },
          { VCR_ST_START, VCR_ST_CONT }, { VCR_ST_WHY_OPEN, VCR_ST_WHY_CONT } },
        { "single (the wrap guard)", 0, 1, 0, 2, { { 0, 3, 4 }, { 0, 4, 5 } },
          { VCR_ST_START, VCR_ST_START }, { VCR_ST_WHY_SINGLE, VCR_ST_WHY_SINGLE } },
    };
    vcr_strip fan_on, s;
    vcr_strip_step o;
    unsigned i, j, k;
    /* a fan's first continuation sets the bit: (0,1,2), then (0,2,3) */
    vcr_strip_open(&fan_on);
    vcr_strip_tri(&fan_on, 0, 1, 2, 1, NULL, &o);
    CHECK(o.kind == VCR_ST_START && !o.set_mode && o.fan == 0, "the first triangle: no write");
    vcr_strip_tri(&fan_on, 0, 2, 3, 1, NULL, &o);
    CHECK(o.kind == VCR_ST_CONT && o.set_mode && o.fan == 1,
          "the fan bit set at the first continuation");
    CHECK(fan_on.a == 0 && fan_on.b == 2 && fan_on.c == 3 && fan_on.odd == 0 && fan_on.fan == 1,
          "the slots (0,2,3), the fan bit held");
    for (i = 0; i < sizeof cs / sizeof cs[0]; i++) {
        unsigned culls[2] = { cs[i].cull, 1 };      /* each case also culling on */
        for (k = 0; k < 2; k++) {
            s = fan_on;
            s.single = cs[i].single;
            if (cs[i].brk)
                vcr_strip_break(&s);
            for (j = 0; j < cs[i].n; j++) {
                vcr_strip_tri(&s, cs[i].t[j][0], cs[i].t[j][1], cs[i].t[j][2], culls[k], NULL,
                              &o);
                if (o.kind != cs[i].kind[j] || o.why != cs[i].why[j]) {
                    fprintf(stderr, "    %s, step %u, cull %u: kind %u why %u\n", cs[i].what, j,
                            culls[k], o.kind, o.why);
                    CHECK(0, "the step the case is about");
                }
                if (o.set_mode || o.fan != 1u || s.fan != 1u) {
                    fprintf(stderr, "    %s, step %u, cull %u: set_mode %u fan %u\n", cs[i].what, j,
                            culls[k], o.set_mode, o.fan);
                    CHECK(0, "a START and the fan after it: the fan bit held, no write");
                }
            }
            CHECK_EQ_U(vcr_strip_close(&s), 1u);    /* still set: the one restore */
        }
    }
    /* the same through the model chip: a fan, a jump, the fan again - one
     * write and the restore (old: none at all, 3 vertices a triangle) */
    {
        static const unsigned t[6][3] = { { 0, 1, 2 }, { 0, 2, 3 }, { 0, 3, 4 },
                                          { 10, 11, 12 }, { 10, 12, 13 }, { 10, 13, 14 } };
        list_run r;
        chip old;
        int cull;
        random_positions(16);
        for (cull = CULL_NONE; cull <= CULL_CCW; cull++) {
            run_list(t, 6, cull, &r);
            CHECK_EQ_U(r.bad, 0u);
            CHECK_EQ_U(r.starts, 2u);
            CHECK_EQ_U(r.verts, 2u * 3u + 4u);
            CHECK_EQ_U(r.mode_writes, 2u);
            chip_reset(&old, mode_of(cull));
            for (i = 0; i < 6; i++)
                send_old(&old, t[i][0], t[i][1], t[i][2]);
            CHECK_EQ_U(old.mode_writes, 0u);
            CHECK_EQ_U(old.verts, 18u);
        }
    }
    /* part A: a fan with a skipped triangle - the START after it, and the
     * single STARTs to its end, keep the primitive's fan bit: one write, one
     * restore */
    {
        unsigned v[20], t[3], sets = 0;
        for (k = 0; k < 20; k++)
            v[k] = k;
        vcr_strip_open(&s);
        for (k = 0; k < 18; k++) {
            d3d_tri(1, v, k, t);
            if (k == 5) {
                vcr_strip_break(&s);
                continue;
            }
            vcr_strip_seq(&s, 1, k, t[0], t[1], t[2], &o);
            sets += o.set_mode;
            CHECK_EQ_U(o.fan, 1u);
            CHECK_EQ_U(o.kind, k > 5 || k == 0 ? VCR_ST_START : VCR_ST_CONT);
        }
        CHECK_EQ_U(sets, 1u);
        CHECK_EQ_U(vcr_strip_close(&s), 1u);
    }
}

TEST(our_fan_decision_is_the_vendors_xor_rule) {
    /* lists made only of the two patterns the design names (section 3.2):
     * "strip" = (prevC, prevB, n), "fan" = (prevA, prevC, n), relative to the
     * previous triangle in D3D order. The rule: the fan bit is set when the
     * detected type equals the last detected one; after a START the slots hold
     * the triangle as sent, which counts as "fan" (section 3.4, sigma = id) */
    unsigned round, i, n, nv, p[3], t[3], last_strip, det_strip, fan_want;
    int cull, bad = 0, mism = 0;
    vcr_strip s;
    vcr_strip_step o;
    chip m;
    random_positions(MAXV);
    for (round = 0; round < 2000; round++) {
        cull = (int)(rnd() % 3);
        n = 2 + rnd() % 300;
        chip_reset(&m, mode_of(cull));
        vcr_strip_open(&s);
        p[0] = 0; p[1] = 1; p[2] = 2;
        nv = 3;
        vcr_strip_tri(&s, p[0], p[1], p[2], cull != CULL_NONE, NULL, &o);
        send(&m, &o);
        bad += !formed_is(&m, cull, p[0], p[1], p[2]);
        last_strip = 0;
        for (i = 1; i < n; i++) {
            det_strip = rnd() & 1;
            if (det_strip) {
                t[0] = p[2]; t[1] = p[1];
            } else {
                t[0] = p[0]; t[1] = p[2];
            }
            t[2] = nv++;
            fan_want = det_strip == last_strip;
            last_strip = det_strip;
            vcr_strip_tri(&s, t[0], t[1], t[2], cull != CULL_NONE, NULL, &o);
            if (o.kind != VCR_ST_CONT || o.fan != fan_want)
                mism++;
            send(&m, &o);
            bad += !formed_is(&m, cull, t[0], t[1], t[2]);
            memcpy(p, t, sizeof p);
        }
        vcr_strip_close(&s);
    }
    CHECK_EQ_I(mism, 0);
    CHECK_EQ_I(bad, 0);
}

/* ---- a triangulated grid, walked at random ------------------------------------------ */
#define GW 12
#define GH 12
#define GT (2 * (GW - 1) * (GH - 1))
static unsigned gt[GT][3];
static unsigned gnb[GT][3], gnn[GT];

static void grid_build(void)
{
    unsigned r, c, i, j, k, n = 0, shared;
    for (r = 0; r + 1 < GH; r++)
        for (c = 0; c + 1 < GW; c++) {
            unsigned v00 = r * GW + c, v01 = v00 + 1, v10 = v00 + GW, v11 = v10 + 1;
            gt[n][0] = v00; gt[n][1] = v01; gt[n][2] = v10; n++;     /* consistently wound */
            gt[n][0] = v01; gt[n][1] = v11; gt[n][2] = v10; n++;
        }
    for (i = 0; i < GT; i++) {
        gnn[i] = 0;
        for (j = 0; j < GT; j++) {
            if (i == j)
                continue;
            for (k = shared = 0; k < 9; k++)
                shared += gt[i][k / 3] == gt[j][k % 3];
            if (shared == 2 && gnn[i] < 3)
                gnb[i][gnn[i]++] = j;
        }
    }
}

TEST(random_meshes) {
    /* 200k triangles from random walks over a triangulated grid, at random
     * positions (so the screen windings mix), each rotated at random, some
     * wound the wrong way, one in 8 degenerate (one index repeated, in any of
     * the three positions), some jumps: the chip's sets and culls equal
     * Direct3D's, and never more vertices than the old walk's 3n */
    static unsigned t[1000][3];
    unsigned total = 0, saved = 0, repeats = 0, cur, k, n;
    int cull;
    list_run r;
    grid_build();
    while (total < 200000) {
        random_positions(GW * GH);
        cull = (int)(rnd() % 3);
        n = 1 + rnd() % 1000;
        cur = rnd() % GT;
        for (k = 0; k < n; k++) {
            memcpy(t[k], gt[cur], sizeof t[k]);
            rotate(t[k], rnd());
            if (rnd() % 32 == 0) {                      /* wound the wrong way */
                unsigned x = t[k][1];
                t[k][1] = t[k][2];
                t[k][2] = x;
            }
            if (rnd() % 8 == 0) {                       /* degenerate: (a,a,c) (a,b,b) (c,b,c) */
                unsigned j = rnd() % 3;
                t[k][(j + 1) % 3] = t[k][j];
            }
            cur = rnd() % 16 == 0 ? rnd() % GT : gnb[cur][rnd() % gnn[cur]];
        }
        run_list((const unsigned (*)[3])t, n, cull, &r);
        CHECK_EQ_U(r.bad, 0u);
        CHECK(r.verts <= 3 * n, "never more than the old walk");
        CHECK_EQ_U(r.verts, 3 * r.starts + r.conts);
        if (cull == CULL_NONE)
            CHECK_EQ_U(r.cull_starts, 0u);
        saved += 3 * n - r.verts;
        repeats += r.repeats;
        total += n;
    }
    CHECK(saved > 0, "a walk over a mesh does continue somewhere");
    CHECK(repeats > total / 16, "the degenerate triangles were met, each a START");
    printf("    random_meshes: %u triangles (%u degenerate), %u vertices saved of %u\n", total,
           repeats, saved, 3 * total);
}

TEST(the_planner_keeps_no_state_outside_its_struct) {
    /* two planners, interleaved, give the same steps as each alone */
    vcr_strip s1, s2, a1;
    vcr_strip_step o1, o2, oa;
    unsigned k, t[3], v[40];
    for (k = 0; k < 40; k++)
        v[k] = k;
    vcr_strip_open(&s1);
    vcr_strip_open(&s2);
    vcr_strip_open(&a1);
    for (k = 0; k < 38; k++) {
        d3d_tri(1, v, k, t);
        vcr_strip_seq(&s1, 1, k, t[0], t[1], t[2], &o1);
        vcr_strip_tri(&s2, t[0], t[1], t[2], 1, NULL, &o2);
        vcr_strip_seq(&a1, 1, k, t[0], t[1], t[2], &oa);
        CHECK(!memcmp(&o1, &oa, sizeof o1), "interleaving changes nothing");
        (void)o2;
    }
}


/* ---- the y sort (part B's tie rule, the review of 2026-12-24) ------------------------ */
static unsigned fbits(float f);

TEST(the_y_sort_is_86boxs_on_every_weak_ordering) {
    /* 86Box's voodoo_setup.c (voodoo_triangle_setup, read 2026-12-24): the
     * (A, B, C) its strict-< decision tree on the three slots' sVy gives, for
     * each of the 13 weak orderings - r: the ranks of slots 0, 1 and 2 */
    static const struct { unsigned r[3], abc[3]; } box[13] = {
        { { 0, 1, 2 }, { 0, 1, 2 } }, { { 0, 2, 1 }, { 0, 2, 1 } }, { { 1, 2, 0 }, { 2, 0, 1 } },
        { { 1, 0, 2 }, { 1, 0, 2 } }, { { 2, 0, 1 }, { 1, 2, 0 } }, { { 2, 1, 0 }, { 2, 1, 0 } },
        { { 0, 0, 1 }, { 1, 0, 2 } }, { { 1, 1, 0 }, { 2, 1, 0 } }, { { 0, 1, 0 }, { 2, 0, 1 } },
        { { 1, 0, 1 }, { 1, 2, 0 } }, { { 1, 0, 0 }, { 2, 1, 0 } }, { { 0, 1, 1 }, { 0, 2, 1 } },
        { { 0, 0, 0 }, { 2, 1, 0 } },
    };
    unsigned i, k, o[3], lo[3], differ = 0, ties = 0;
    float y[3];
    for (i = 0; i < 13; i++) {
        for (k = 0; k < 3; k++)
            y[k] = 16.0f * (float)box[i].r[k] + 20.5f;
        y_sort(y, 1, o);
        if (memcmp(o, box[i].abc, sizeof o)) {
            printf("    ranks %u %u %u: model %u %u %u, 86Box %u %u %u\n", box[i].r[0], box[i].r[1],
                   box[i].r[2], o[0], o[1], o[2], box[i].abc[0], box[i].abc[1], box[i].abc[2]);
            CHECK(0, "the model's y sort is 86Box's");
        }
        y_sort(y, 0, lo);
        ties += box[i].r[0] == box[i].r[1] || box[i].r[1] == box[i].r[2] ||
                box[i].r[0] == box[i].r[2];
        differ += memcmp(o, lo, sizeof o) != 0;
    }
    CHECK_EQ_U(ties, 7u);
    CHECK_EQ_U(differ, 7u);                 /* the two priorities part at a tie, and only there */
    /* -0 and +0 are one y to a float compare, and to the planner */
    y[0] = 0.0f; y[1] = -0.0f; y[2] = 16.0f;
    y_sort(y, 1, o);
    CHECK(o[0] == 1 && o[1] == 0 && o[2] == 2, "-0 ties +0: the higher slot first");
    CHECK_EQ_U(vcr_strip_yeq(fbits(0.0f), fbits(-0.0f)), 1u);
    CHECK_EQ_U(vcr_strip_yeq(fbits(0.0f), 0x00000001u), 0u);   /* the least denormal is not 0 */
    /* the planner's compare is the float compare on every word that is not a NaN */
    {
        unsigned n_eq = 0, n = 0;
        rng = 0x6c8e9cf5u;
        for (k = 0; k < (1u << 20); k++) {
            unsigned u = rnd(), v = (k & 3) == 0 ? u : (k & 3) == 1 ? u ^ 0x80000000u :
                                   (k & 3) == 2 ? (u & 0x80000000u) : rnd();
            float fu, fv;
            memcpy(&fu, &u, sizeof fu);
            memcpy(&fv, &v, sizeof fv);
            CHECK_EQ_U(vcr_strip_ynan(u), (unsigned)(isnan(fu) != 0));
            if (isnan(fu) || isnan(fv))
                continue;
            n++;
            n_eq += !(fu < fv) && !(fv < fu);
            if (vcr_strip_yeq(u, v) != (unsigned)(!(fu < fv) && !(fv < fu))) {
                printf("    words %08x %08x\n", u, v);
                CHECK(0, "vcr_strip_yeq is the float compare");
                break;
            }
        }
        CHECK(n_eq > n / 5 && n_eq < n, "the words cover both answers");
    }
}

/* a triangle (0,1,2) START, then t2 continued or not, with the y keys given:
 * the step, and the planner after it */
static vcr_strip_step tie_step(const unsigned t2[3], const float yv[4], int keyed, vcr_strip *s)
{
    vcr_strip_step o;
    unsigned y[3], k;
    for (k = 0; k < 4; k++)
        VF[k] = yv[k];
    vcr_strip_open(s);
    for (k = 0; k < 3; k++)
        y[k] = ykey(k);
    vcr_strip_tri(s, 0, 1, 2, 0, keyed ? y : NULL, &o);
    for (k = 0; k < 3; k++)
        y[k] = ykey(t2[k]);
    vcr_strip_tri(s, t2[0], t2[1], t2[2], 0, keyed ? y : NULL, &o);
    return o;
}

TEST(the_tie_rule_on_its_own_terms) {
    /* after the START (0,1,2) the slots hold 0 1 2. A strip step (1,3,2)
     * writes 3 over slot 0 (the oldest): 1 is in slot 1, 3 in 0, 2 in 2, where
     * a START would put them in 0, 1, 2 - so 1 and 3 swap order and 2 keeps
     * its place after both. A fan step (0,2,3) writes 3 over slot 1 (the second
     * oldest): 0 0, 2 2, 3 1 - so 2 and 3 swap. A tie that keeps its order
     * continues; one that swaps is a START, why TIE; no keys (the census):
     * today's CONT */
    static const unsigned strip2[3] = { 1, 3, 2 }, fan2[3] = { 0, 2, 3 };
    static const struct {
        const char *what;
        const unsigned *t2;
        float y[4];
        unsigned kind;
    } cs[] = {
        { "strip, no tie", strip2, { 20.5f, 36.5f, 52.5f, 68.5f }, VCR_ST_CONT },
        { "strip, 1 and 2 tied: kept", strip2, { 20.5f, 36.5f, 36.5f, 68.5f }, VCR_ST_CONT },
        { "strip, 3 and 2 tied: kept", strip2, { 20.5f, 36.5f, 52.5f, 52.5f }, VCR_ST_CONT },
        { "strip, 1 and 3 tied: swapped", strip2, { 20.5f, 36.5f, 52.5f, 36.5f }, VCR_ST_START },
        { "strip, all three tied", strip2, { 20.5f, 36.5f, 36.5f, 36.5f }, VCR_ST_START },
        { "fan, 0 and 2 tied: kept", fan2, { 36.5f, 20.5f, 36.5f, 68.5f }, VCR_ST_CONT },
        { "fan, 0 and 3 tied: kept", fan2, { 36.5f, 20.5f, 52.5f, 36.5f }, VCR_ST_CONT },
        { "fan, 2 and 3 tied: swapped", fan2, { 20.5f, 36.5f, 52.5f, 52.5f }, VCR_ST_START },
        { "fan, +0 and -0: one y", fan2, { 20.5f, 36.5f, 0.0f, -0.0f }, VCR_ST_START },
        { "fan, 0 and the least denormal: two", fan2, { 20.5f, 36.5f, 0.0f, 1e-45f }, VCR_ST_CONT },
        { "fan, a NaN", fan2, { NAN, 36.5f, 52.5f, 68.5f }, VCR_ST_START },
        { "strip, a NaN at the new vertex", strip2, { 20.5f, 36.5f, 52.5f, NAN }, VCR_ST_START },
    };
    vcr_strip s;
    vcr_strip_step o;
    unsigned i;
    CHECK_EQ_U(VCR_ST_WHY_TIE, 6u);
    for (i = 0; i < sizeof cs / sizeof cs[0]; i++) {
        o = tie_step(cs[i].t2, cs[i].y, 1, &s);
        if (o.kind != cs[i].kind ||
            o.why != (cs[i].kind == VCR_ST_CONT ? VCR_ST_WHY_CONT : VCR_ST_WHY_TIE)) {
            printf("    %s: kind %u why %u\n", cs[i].what, o.kind, o.why);
            CHECK(0, "the tie rule");
        }
        if (o.kind == VCR_ST_START)
            CHECK(o.v[0] == cs[i].t2[0] && o.v[1] == cs[i].t2[1] && o.v[2] == cs[i].t2[2] &&
                  s.pa == 0 && s.pb == 1 && s.pc == 2, "a tie START: as sent, slots 0 1 2");
        o = tie_step(cs[i].t2, cs[i].y, 0, &s);
        CHECK(o.kind == VCR_ST_CONT && o.v[0] == 3, "no keys: today's continuation");
        if (cs[i].t2 == strip2)
            CHECK(s.a == 1 && s.b == 2 && s.c == 3 && s.pa == 1 && s.pb == 2 && s.pc == 0,
                  "strip: (1,2,3) in slots 1 2 0");
        else
            CHECK(s.a == 0 && s.b == 2 && s.c == 3 && s.pa == 0 && s.pb == 2 && s.pc == 1,
                  "fan: (0,2,3) in slots 0 2 1");
    }
    /* the rule needs no lookahead of its own: a third triangle on the
     * continued strip, (2,3,4) - 4 over slot 1 (the oldest, 1) - with 2 and 4
     * on one y: 2 is in slot 2, 4 in 1, a START's order 0 then 2: swapped */
    {
        unsigned y[3], k;
        static const float yv[5] = { 20.5f, 36.5f, 52.5f, 68.5f, 52.5f };
        for (k = 0; k < 5; k++)
            VF[k] = yv[k];
        vcr_strip_open(&s);
        y[0] = ykey(0); y[1] = ykey(1); y[2] = ykey(2);
        vcr_strip_tri(&s, 0, 1, 2, 0, y, &o);
        y[0] = ykey(1); y[1] = ykey(3); y[2] = ykey(2);
        vcr_strip_tri(&s, 1, 3, 2, 0, y, &o);
        CHECK(o.kind == VCR_ST_CONT, "(1,3,2) on four y's");
        y[0] = ykey(2); y[1] = ykey(3); y[2] = ykey(4);
        vcr_strip_tri(&s, 2, 3, 4, 0, y, &o);
        CHECK(o.kind == VCR_ST_START && o.why == VCR_ST_WHY_TIE, "(2,3,4): 2 and 4 swapped");
        VF[4] = 84.5f;
        vcr_strip_tri(&s, 3, 4, 5, 0, NULL, &o);   /* (any next one: the slots are a START's) */
        CHECK(s.pa == 1 && s.pb == 2 && s.pc == 0, "a strip step after the START");
    }
}

/* the tied layouts: n random grid walks (positions tied_positions or a
 * regular grid, every row one y), each rotated at random, some wound the
 * wrong way, some degenerate */
static unsigned tie_walk(unsigned (*t)[3], unsigned n)
{
    unsigned k, cur = rnd() % GT;
    for (k = 0; k < n; k++) {
        memcpy(t[k], gt[cur], sizeof t[k]);
        rotate(t[k], rnd());
        if (rnd() % 32 == 0) {
            unsigned x = t[k][1];
            t[k][1] = t[k][2];
            t[k][2] = x;
        }
        if (rnd() % 16 == 0) {
            unsigned j = rnd() % 3;
            t[k][(j + 1) % 3] = t[k][j];
        }
        cur = rnd() % 16 == 0 ? rnd() % GT : gnb[cur][rnd() % gnn[cur]];
    }
    return n;
}

TEST(autostrip_never_changes_the_y_sort) {
    /* on layouts where two vertices of a triangle share a y all the time:
     * with the keys every triangle the chip forms is set up from the (A, B, C)
     * of the three-vertex stream - with a tie's higher slot first (86Box) and
     * with its lower first - every tie START was one the sort needed, and
     * never more vertices than the old walk; without them (the census's
     * shadow, and part B before the review) the sort differs, which is the
     * defect the rule removes */
    static const char *const lname[4] = { "random x, four rows", "a regular grid, rows on one y",
                                          "random x, two rows, NaNs", "random, no ties" };
    static unsigned t[1000][3];
    unsigned total = 0, round = 0, k, n, v[302];
    unsigned ties = 0, nans = 0, diff_free = 0, diff_low_free = 0, a_conts = 0, a_diff = 0;
    unsigned lt[4] = { 0 }, lk[4] = { 0 }, lf[4] = { 0 };
    int cull;
    list_run r, f;
    grid_build();
    while (total < 120000) {
        unsigned layout = round++ % 4;
        cull = (int)(rnd() % 3);
        if (layout == 0) {                              /* random x, four rows */
            tied_positions(GW * GH, 4, 0);
        } else if (layout == 1) {                       /* the regular grid: a terrain */
            for (k = 0; k < GW * GH; k++) {
                VX[k] = (long long)(k % GW) * 19;
                VY[k] = (long long)(k / GW) * 36;
                VF[k] = (float)VY[k];
            }
        } else if (layout == 2) {                       /* random x, two rows, NaNs */
            tied_positions(GW * GH, 2, 40);
        } else {                                        /* no ties at all: no cost */
            random_positions(GW * GH);
        }
        n = tie_walk(t, 1 + rnd() % 1000);
        run_list_y((const unsigned (*)[3])t, n, cull, 1, &r);
        run_list_y((const unsigned (*)[3])t, n, cull, 0, &f);
        CHECK_EQ_U(r.bad, 0u);
        CHECK_EQ_U(f.bad, 0u);
        CHECK_EQ_U(r.sort_diff, 0u);
        CHECK_EQ_U(r.sort_diff_low, 0u);
        CHECK_EQ_U(r.tie_unneeded, 0u);
        CHECK(r.verts <= 3 * n, "never more than the old walk");
        CHECK_EQ_U(r.verts, 3 * r.starts + r.conts);
        if (layout == 3)
            CHECK(r.verts == f.verts || r.ties > 0, "no tie, no cost");
        lt[layout] += n;
        lk[layout] += r.verts;
        lf[layout] += f.verts;
        ties += r.ties;
        nans += r.tie_nan;
        diff_free += f.sort_diff;
        diff_low_free += f.sort_diff_low;
        total += n;
    }
    CHECK(ties > total / 50, "the tie rule was met, often");
    CHECK(nans > 0, "and a NaN key");
    CHECK(diff_free > total / 50, "without the keys the sort differs (part B before the review)");
    CHECK(diff_low_free > total / 50, "under either tie priority");
    /* strips and fans as lists on two rows - a band, a HUD bar - and part A's
     * own stream over the same strip, which the rule does not touch (its y-tie
     * A/B on .124 decides it): counted, not asserted */
    for (k = 0; k < 302; k++) {
        v[k] = k;
        VX[k] = (long long)k * 10;
        VY[k] = (k & 1) ? 100 : 0;
        VF[k] = (float)VY[k];
    }
    for (n = 2; n <= 300; n += 11) {
        unsigned fan;
        for (fan = 0; fan < 2; fan++) {
            for (k = 0; k < n; k++)
                d3d_tri((int)fan, v, k, t[k]);
            for (cull = CULL_NONE; cull <= CULL_CCW; cull++) {
                run_list_y((const unsigned (*)[3])t, n, cull, 1, &r);
                CHECK_EQ_U(r.bad, 0u);
                CHECK_EQ_U(r.sort_diff, 0u);
                CHECK_EQ_U(r.tie_unneeded, 0u);
                ties += r.ties;
            }
            {
                vcr_strip s;
                vcr_strip_step o;
                chip m, old;
                unsigned tt[3];
                chip_reset(&m, 0);
                chip_reset(&old, 0);
                vcr_strip_open(&s);
                for (k = 0; k < n; k++) {
                    d3d_tri((int)fan, v, k, tt);
                    vcr_strip_seq(&s, fan, k, tt[0], tt[1], tt[2], &o);
                    send(&m, &o);
                    send_old(&old, tt[0], tt[1], tt[2]);
                    a_conts += o.kind == VCR_ST_CONT;
                    a_diff += o.kind == VCR_ST_CONT && memcmp(m.fs, old.fs, sizeof m.fs) != 0;
                }
                vcr_strip_close(&s);
            }
        }
    }
    printf("    the y sort: %u triangles, %u tie STARTs (%u for a NaN); without the keys %u "
           "(lower-first %u) took another (A, B, C)\n", total, ties, nans, diff_free, diff_low_free);
    for (k = 0; k < 4; k++)
        printf("    %-30s %6u triangles: %6u vertices with the keys, %6u without, %6u old\n",
               lname[k], lt[k], lk[k], lf[k], 3 * lt[k]);
    printf("    part A on the two-row strip and fan (not changed here): %u of %u continued "
           "triangles take another (A, B, C)\n", a_diff, a_conts);
}

/* ---- the S/W guard's threshold (4.2): on the bits, against the host's float compare ---- */
static unsigned fbits(float f)
{
    unsigned u;
    memcpy(&u, &f, sizeof u);
    return u;
}
static float bitsf(unsigned u)
{
    float f;
    memcpy(&f, &u, sizeof f);
    return f;
}
static int big_by_float(float f) { return isnan(f) || fabsf(f) > 256.0f; }

TEST(the_guard_is_256_in_magnitude_on_the_bits) {
    static const float edge[] = { 0.0f, -0.0f, 1.0f, -1.0f, 255.0f, 255.99998f, 256.0f, -256.0f,
                                  256.00003f, -256.00003f, 257.0f, -257.0f, 300.0f, -300.0f,
                                  65536.0f, 1e30f, -1e30f, 1e-40f, -1e-40f, 3.4028235e38f };
    unsigned i, k, n_big = 0, wrong_signed = 0, wrong_vendor = 0;
    CHECK_EQ_U(VCR_ST_GUARD_BITS, fbits(256.0f));
    for (i = 0; i < sizeof edge / sizeof edge[0]; i++)
        CHECK_EQ_U(vcr_strip_big(fbits(edge[i])), (unsigned)big_by_float(edge[i]));
    /* the next float either side of 256, both signs */
    CHECK_EQ_U(vcr_strip_big(fbits(nextafterf(256.0f, 1e9f))), 1u);
    CHECK_EQ_U(vcr_strip_big(fbits(nextafterf(256.0f, 0.0f))), 0u);
    CHECK_EQ_U(vcr_strip_big(fbits(nextafterf(-256.0f, -1e9f))), 1u);
    CHECK_EQ_U(vcr_strip_big(fbits(nextafterf(-256.0f, 0.0f))), 0u);
    /* infinities and every kind of NaN: big */
    CHECK_EQ_U(vcr_strip_big(fbits(INFINITY)), 1u);
    CHECK_EQ_U(vcr_strip_big(fbits(-INFINITY)), 1u);
    CHECK_EQ_U(vcr_strip_big(0x7fc00000u), 1u);         /* quiet */
    CHECK_EQ_U(vcr_strip_big(0xffc00000u), 1u);         /* negative quiet */
    CHECK_EQ_U(vcr_strip_big(0x7f800001u), 1u);         /* signalling */
    CHECK_EQ_U(vcr_strip_big(0xffffffffu), 1u);
    /* 2^24 random words, every exponent: the bit test is the float compare */
    rng = 0x2545f491u;
    for (k = 0; k < (1u << 24); k++) {
        unsigned u = rnd();
        int want = big_by_float(bitsf(u));
        if (vcr_strip_big(u) != (unsigned)want) {
            CHECK(0, "vcr_strip_big disagrees with the float compare");
            printf("    word %08x\n", u);
            break;
        }
        n_big += (unsigned)want;
        /* old-buggy shapes, counted: a signed compare of the whole word calls
         * every negative value small; 3dfx's NT HAL rule (positive past 257)
         * misses -300 and 256.5 alike */
        wrong_signed += (unsigned)((int)u > (int)VCR_ST_GUARD_BITS) != (unsigned)want;
        wrong_vendor += (unsigned)(!isnan(bitsf(u)) && bitsf(u) > 257.0f) != (unsigned)want;
    }
    CHECK(n_big > (1u << 24) / 4 && n_big < (1u << 24), "the words cover both answers");
    CHECK(wrong_signed > (1u << 24) / 8, "a signed compare of the word would be wrong");
    CHECK(wrong_vendor > (1u << 24) / 8, "the positive-only 257 rule would be wrong");
    CHECK_EQ_U(vcr_strip_big(fbits(-300.0f)), 1u);
    CHECK_EQ_U((unsigned)((int)fbits(-300.0f) > (int)VCR_ST_GUARD_BITS), 0u);   /* the signed bug */
    CHECK_EQ_U(vcr_strip_big(fbits(256.5f)), 1u);       /* inside the vendor's 257 */
    printf("    the_guard: %u of 2^24 random words big, the signed compare wrong on %u, "
           "the 257 rule on %u\n", n_big, wrong_signed, wrong_vendor);
}

MUNIT_MAIN("vcr-kmd strip and fan planner (vcr_3dstrip.h, G49 4.1)", {
    RUN(the_model_uses_the_setup_units_bits);
    RUN(explicit_strip_sends_n_plus_2_vertices_the_old_walk_sent_3n);
    RUN(every_strip_and_fan_triangle_reaches_the_chip_with_its_d3d_vertices);
    RUN(the_chip_culls_exactly_what_d3d_culls);
    RUN(a_fan_sets_the_fan_bit_once_and_gives_it_back);
    RUN(autostrip_continues_a_shared_edge_in_any_rotation);
    RUN(autostrip_restarts_where_it_must);
    RUN(a_start_leaves_the_fan_bit_as_it_is);
    RUN(our_fan_decision_is_the_vendors_xor_rule);
    RUN(random_meshes);
    RUN(the_planner_keeps_no_state_outside_its_struct);
    RUN(the_y_sort_is_86boxs_on_every_weak_ordering);
    RUN(the_tie_rule_on_its_own_terms);
    RUN(autostrip_never_changes_the_y_sort);
    RUN(the_guard_is_256_in_magnitude_on_the_bits);
})
