"""vcr-kmd D3D HAL (clean-room lane): G49 PART B - indexed lists autostripped
on the chip, Diag\\D3DFastSetup bit 3 (VCR_FS_AUTOSTRIP), default OFF
(2026-12-24). Host-proven here; NOT yet run on silicon.

Design voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/designs/G49.md sections
3.2, 4.1 (vcr_strip_tri), 4.3 and 7. INDEXEDTRIANGLELIST (3) and
INDEXEDTRIANGLELIST2 (26) send a triangle that shares the edge the setup unit
keeps as ONE vertex and an sDrawTriCMD - what 3dfx's NT HAL did with these two
opcodes. TRIANGLELIST is never autostripped. Bits 2 and 3 are independent: bit
3 alone arms part B alone.

The program is part A's (tests/python/test_vcr_kmd_strip_a.py: the traced PCI
FIFO, the setup unit model, the fakes, the driver's TRUE functions pasted in
per tree) with a third side and part B's own proofs:

1. BIT 3 CLEAR IS PART A EXACTLY. The same DP2 streams - indexed lists in
   strip order, rotated, wound the other way, as fans, fans turning into
   strips, quad grids (one with rows of equal y), random with jumps, walks
   that ask for every kind of step, degenerate and repeated indices, an index
   out of range mid-list; every other primitive kind between them, the S/W
   guard, cull NONE/CW/CCW, fog, two texture stages, two calls, slow and
   stalled chips, truncated streams - run on PART A's tree (the commit whose
   subject starts "vcr-kmd D3D G49 part A (clean-room lane): a stall the FIFO
   guard recovers", found with git log --grep, so a rebase does not lose it;
   git archive into a scratch dir) and on this one, with Diag\\D3DFastSetup
   ABSENT and with every explicit word that has bit 3 clear - with and
   without bit 2, 0x100, a free bit, every other bit: every register write
   and every status read, in order, the counters (part A's 51 counters
   included), the census and every log line the same. The words with bits 2
   and 3 both clear are also compared with the BASE tree (25830b52, before
   part A) - part A's own digest proof against it stays in
   test_vcr_kmd_strip_a.py. A clone without part A's commit compares against
   the frozen digest of part A's run (FROZEN_B).

2. THE SAME TRIANGLES. With bit 3 set - alone, with the credit, VERIFY,
   NORESERVE, PRUNE, the guard off, and with bit 2 too - the register stream
   goes to the independent setup-unit model: the same triangles (the same
   vertex words, the same culling decision, the same parameters) as the
   three-vertex stream, fewer vertex commands where continuation applies,
   and each triangle a START or a CONT, with sSetupMode's fan bit, exactly
   where an ORACLE puts it: a second, independent formulation of section 4.1
   that tracks the chip's PHYSICAL slots by age, takes a strip step when the
   slot a triangle drops is the oldest and a fan step when it is the
   second-oldest, and continues under culling only when the parity of the
   permutation from Direct3D's order to the slots equals the chip's
   ping-pong - every other triangle a START. A repeated index is a START and
   closes the strip, an index out of range breaks it, every DP2 command
   opens it again, a vertex past the S/W guard turns everything after it into
   STARTs, sSetupMode's fan bit is never on outside a list (each list's mode
   writes counted against the oracle's), the census and 513 what 53/54 count
   what was sent, and where no list is part B's the stream is part A's
   tree's register for register. And (the 2026-12-24 review) every triangle
   is set up from the same (A, B, C) as the three-vertex stream's: the model
   sorts the three slots by sVy as 86Box's setup unit does - a tie the higher
   slot first - and part B's triangles must sort as the three-vertex
   stream's do (P2_SORT), while the oracle STARTs a continuation whose slots
   sort otherwise than the START's, or that has a NaN y (BW_TIE). Streams
   with ties run in proof 2 only (t_ties: a quad grid on rows of one y, a
   band strip, a fan with rim pairs on one y at both parities, two y's the
   0.5 bias makes one, a NaN y, 400 random lists on two to four rows), so
   proof 1's streams and digest are untouched; part A's strip and fan on the
   same vertices are COUNTED (asort), not failed - part A applies no tie
   rule and its stream is proven unchanged.

3. A RECOVERED STALL COSTS ONE TRIANGLE. As part A's proof 3, for bit 3: at
   every write of a stream of lists, every third write of a longer one, once
   and three times, and in random streams; in the driver's view the path
   forms the three-vertex stream's own triangles in order, at most one short
   a recovery; in the chip's view only those; no vertex command after a reset
   before the state, no DRAW before its BEGIN; the census counts what was
   drawn; with bit 3 clear the recovery is part A's tree's; and in a stream
   of lists with ties (the last), what is drawn is set up from the
   three-vertex stream's (A, B, C) (P3_SORT). What the chip lost to one
   recovery is measured (STATSB3 chip1_b, chip1_c).

Every check names a category (P1_TRACE, P2_PATTERN, P2_GUARD, P2_FAN,
P3_LOST, ...); the mutation tests break the driver on purpose and assert
which category catches each breakage; STATSB/STATSB3 say how much each proof
saw.
"""
import hashlib
import io
import platform
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

import test_vcr_kmd_strip_a as A

REPO, KMD_REL, KMD = A.REPO, A.KMD_REL, A.KMD
BASE = A.BASE
# part A's commit, by its subject: not a hash, so a rebase before it lands loses nothing
PART_A_GREP = "^vcr-kmd D3D G49 part A (clean-room lane): a stall the FIFO guard recovers"
# md5 of part A's tree's proof-1 lines (its register stream, counters - part A's 51 ones
# included - and log lines, case by case: the program's E lines, which must equal its D
# lines). What a clone without part A's commit compares against. Changing the streams or
# the fakes changes them: recompute with part A's commit present, from the E lines
FROZEN_B = "21b901b36e344118d50b4a8f88a736f5"
FROZEN_B_LINES = 20249
FROZEN_B_QUICK = "b8e869effef2d2e6826709aa25a8865b"
# what the full run exercised at least (STATSB; 2026-12-24, with the y-tie rule and t_ties,
# measured blive 21978, bcont 140414, bfan_cont 48332, bswitch 23083, bcull_drawn 51258, bculled
# 51991, bcull_starts 7370, brestart 2807, btrips 5010, bgave_live 4238, brefused 287, bskipped
# 4306, brepeat 7519, alive 504, both 251, p2 21692, p2_pa 529; btie 9860 tie STARTs, btie_cont
# 3787 continued triangles with two vertices on one y, asort 6 - part A's continued triangles
# on t_ties' band and fan set up from another (A, B, C), counted: the sort model sees it)
FLOORS = {"blive": 15000, "bcont": 100000, "bfan_cont": 30000, "bswitch": 15000, "bcull_drawn": 35000,
          "bculled": 35000, "bcull_starts": 4500, "brestart": 2000, "btrips": 3500, "bgave_live": 3000,
          "brefused": 200, "bskipped": 3000, "brepeat": 5000, "alive": 350, "both": 150, "p2": 15000,
          "p2_pa": 350, "btie": 7000, "btie_cont": 2500, "asort": 1}
# STATSB3 (measured p3 14842, recov_b 18966, recov_c 28281, rec_mid 5625; before the tied
# stream was added 8128, 8839, 15502, 1919)
FLOORS3 = {"p3": 6000, "recov_b": 6000, "recov_c": 10000, "rec_mid": 1300}
# the most ONE recovery cost the chip on each path (STATSB3), measured: the three-vertex path
# 3 triangles, bit 3 6 - part A's bit 2 measured 6 too (test_vcr_kmd_strip_a.py CHIP1)
CHIP1 = {"chip1_c": 3, "chip1_b": 6}


def _git_tree(rev, dst):
    """rev's include/, common/ and display/ under dst, or None when this clone lacks it"""
    r = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", rev,
                        f"{KMD_REL}/include", f"{KMD_REL}/common", f"{KMD_REL}/display"],
                       capture_output=True)
    if r.returncode != 0:
        return None
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        try:
            t.extractall(dst, filter="data")
        except TypeError:                   # a Python without extraction filters
            t.extractall(dst)
    root = Path(dst) / KMD_REL
    return {rel: (root / rel).read_text(encoding="latin-1") for rel in A.FILES}, root


def _part_a_commit():
    """part A's final commit, found by its subject (None: not in this clone)"""
    r = subprocess.run(["git", "-C", str(REPO), "log", "--format=%H", "--grep=" + PART_A_GREP,
                        "-n", "1"], capture_output=True, text=True)
    h = r.stdout.strip() if r.returncode == 0 else ""
    return h or None


# ---- the program: part A's, with a third side ------------------------------------------

COMMON_H = A.COMMON_H.replace("int run_new(const hcase *k, hres *r);\n",
                              "int run_new(const hcase *k, hres *r);\n"
                              "int run_pa(const hcase *k, hres *r);\n")
assert COMMON_H != A.COMMON_H

# part A's run(): side 0 the base tree, else this one. Here side 2 is part A's tree
_RUN_A = ("#ifdef HAVE_BASE\n    if (!side)\n        run_base(k, &s->r);\n    else\n#endif\n"
          "        run_new(k, &s->r);\n")
_RUN_B = ("#ifdef HAVE_BASE\n    if (side == 0)\n        run_base(k, &s->r);\n    else\n#endif\n"
          "#ifdef HAVE_PA\n    if (side == 2)\n        run_pa(k, &s->r);\n    else\n#endif\n"
          "        run_new(k, &s->r);\n")

MODEL_B = r'''
/* ==== G49 PART B (test_vcr_kmd_strip_b.py): indexed lists autostripped, bit 3 ==== */
#define FS_STRIP 0x04u
#define FS_AUTOSTRIP 0x08u
#define FS_NOGUARD 0x100u
#define FS_BITS (FS_STRIP | FS_AUTOSTRIP | FS_NOGUARD)
/* fast_arm's rule: the IMPLEMENTED bits (0x17f), VERIFY and NORESERVE only with the
 * credit, NOGUARD only with bit 2 or 3 */
static hu32 armed_new(hu32 w)
{
    hu32 f = w & 0x17fu;
    if (!(f & 0x02u))
        f &= ~0x60u;
    if (!(f & (FS_STRIP | FS_AUTOSTRIP)))
        f &= ~FS_NOGUARD;
    return f;
}
/* bit 3 clear: without and with bit 2, the default, the credit, VERIFY, 0x100 (NOGUARD,
 * nothing without bits 2/3), PRUNE, a free bit, every other bit */
static const hu32 P1W[] = { 0x00, 0x01, 0x03, 0x04, 0x05, 0x07, 0x11, 0x13, 0x15, 0x17, 0x24,
                            0x37, 0x80, 0x100, 0x104, 0x115, 0x117, 0x200, 0xfffffff3u,
                            0xfffffff7u };
/* bit 3 set: alone, packed, the credit, the default + 3, VERIFY, NORESERVE, PRUNE, the
 * guard off (test only), every other bit but 2; then with bit 2 too */
static const hu32 P2W[] = { 0x08, 0x09, 0x0a, 0x0b, 0x18, 0x19, 0x1b, 0x3a, 0x5b, 0x88, 0x108,
                            0x119, 0xfffffffbu, 0x0c, 0x0d, 0x1d, 0x1f, 0x11d, 0xffffffffu };
#define NP1 (int)(sizeof P1W / sizeof P1W[0])
#define NP2 (int)(sizeof P2W / sizeof P2W[0])
static int have_base, have_pa;
static snap SA, SB, SC, SP;
/* what the proofs exercised - the test asserts each is well above zero */
static struct {
    long p1, p1_pa, p1_base, p2, p2_pa, blive, alive, both, bcont, bfan_cont, bswitch,
        bcull_drawn, bculled, bcull_starts, brestart, btrips, bgave, bgave_live, brefused,
        bskipped, brepeat;
    /* the y sort (2026-12-24 review): part B's tie STARTs, its continued triangles with two
     * vertices on one y (the rule let them through), and part A's continued triangles set up
     * from another (A, B, C) than the three-vertex stream's - its own exposure, measured */
    long btie, btie_cont, asort;
    /* proof 3, [0] the three-vertex path and [1] bit 3 */
    long p3, p3_pa, recov[2], lost[2], chip_lost[2], chip1[2], rec_mid;
} ST;

/* the counters both trees have, and part A's 51 ones */
static u64 h_res2(const hres *r)
{
    u64 h = h_res(r);
    int i;
    for (i = 0; i < 4; i++)
        h = fnv(h, r->live[i]);
    return h;
}
static int same_trace(const snap *a, const snap *b)
{
    return a->n == b->n && !memcmp(a->t, b->t, (size_t)(a->n < TRMAX ? a->n : TRMAX) * sizeof(tr_ent));
}
static int same_tri(const mtri *a, const mtri *b)
{
    return a->h[0] == b->h[0] && a->h[1] == b->h[1] && a->h[2] == b->h[2] && a->drawn == b->drawn &&
           a->mode == b->mode && a->span == b->span;
}
/* set up from the same (A, B, C): the setup unit's y sort of the slots (the model's s) */
static int same_sort(const mtri *a, const mtri *b)
{
    return a->s[0] == b->s[0] && a->s[1] == b->s[1] && a->s[2] == b->s[2];
}
/* ref against b: the trace entry by entry, the counters, every log line */
static void cmp_run(const snap *ref, const snap *b, const char *ct, const char *cr, const char *cl,
                    const char *what)
{
    int i;
    if (ref->n != b->n) {
        fail(ct, "%d entries on %s, %d here", ref->n, what, b->n);
    } else {
        for (i = 0; i < ref->n && i < TRMAX; i++)
            if (ref->t[i].k != b->t[i].k || ref->t[i].off != b->t[i].off || ref->t[i].val != b->t[i].val) {
                fail(ct, "entry %d: %s %d %x %x, here %d %x %x", i, what, ref->t[i].k, ref->t[i].off,
                     ref->t[i].val, b->t[i].k, b->t[i].off, b->t[i].val);
                break;
            }
    }
    if (h_res2(&ref->r) != h_res2(&b->r))
        fail(cr, "counters: tris %u/%u payload %u/%u fast %x/%x 51 %u/%u au %u/%u", ref->r.tris,
             b->r.tris, ref->r.payload, b->r.payload, ref->r.d3d_fast, b->r.d3d_fast,
             ref->r.live[1], b->r.live[1], ref->r.au[1], b->r.au[1]);
    if (ref->nlg != b->nlg) {
        fail(cl, "%d lines on %s, %d here", ref->nlg, what, b->nlg);
    } else {
        for (i = 0; i < ref->nlg && i < LGMAX; i++)
            if (strcmp(ref->lg[i].full, b->lg[i].full) || ref->lg[i].a != b->lg[i].a ||
                ref->lg[i].b != b->lg[i].b || ref->lg[i].c != b->lg[i].c || ref->lg[i].d != b->lg[i].d) {
                fail(cl, "line %d: %s \"%s\", here \"%s\"", i, what, ref->lg[i].full, b->lg[i].full);
                break;
            }
    }
}
/* the counters a stream's drawing decides (not the payload, the switch or the log) */
static int same_counts(const hres *a, const hres *b)
{
    return a->rc[0] == b->rc[0] && a->rc[1] == b->rc[1] && a->prepared == b->prepared &&
           a->tris == b->tris && a->g2d_ok == b->g2d_ok && a->give_ups == b->give_ups &&
           a->cs_first == b->cs_first && a->cs_mid == b->cs_mid &&
           !memcmp(a->cs_cmds, b->cs_cmds, sizeof a->cs_cmds) &&
           !memcmp(a->cs_tris, b->cs_tris, sizeof a->cs_tris) && !memcmp(a->st, b->st, sizeof a->st) &&
           !memcmp(a->au, b->au, sizeof a->au) && !memcmp(a->live, b->live, sizeof a->live);
}

/* ---- what the builder knows of each IL / IL2 command: its triangles, absolute ids ---- */
#define BTRI 96
typedef struct { int valid; hu32 il2, base, n, ok, cull; hu32 id[BTRI][3]; } bspan;
static bspan BS[MSPAN];
static hu32 bcull;
static hu32 IX[3 * BTRI];
static void bb_begin(hu32 nverts, hu32 stride, hu32 stages)
{
    int i;
    b_begin(nverts, stride, stages);
    bcull = 3;                              /* ctx_defaults: D3DCULL_CCW */
    for (i = 0; i < MSPAN; i++)
        BS[i].valid = 0;
}
static void bb_rs(hu32 st, hu32 v)
{
    b_rs(st, v);
    if (st == 22)
        bcull = v;
}
static void bb_note(int il2, hu32 s, hu32 n, const hu32 *ix)
{
    hu32 j, q;
    if (nx < MSPAN) {
        bspan *b = &BS[nx];
        b->valid = n <= BTRI;
        b->il2 = (hu32)il2;
        b->base = il2 ? s & 0xffffu : 0;
        b->n = n;
        b->ok = (hu32)b_ok();
        b->cull = bcull == 2 || bcull == 3;     /* compute_regs: SM_CULL for CW and CCW */
        for (j = 0; j < n && j < BTRI; j++)
            for (q = 0; q < 3; q++)
                b->id[j][q] = b->base + (ix[3 * j + q] & 0xffffu);
    }
}
static void bb_il(hu32 n, const hu32 *ix) { bb_note(0, 0, n, ix); b_il(n, ix); }
static void bb_il2(hu32 s, hu32 n, const hu32 *ix) { bb_note(1, s, n, ix); b_il2(s, n, ix); }

static int b_span(int sp)                   /* an IL or IL2 the builder made */
{
    return sp >= 0 && sp < nx && sp < MSPAN && (X[sp].op == 3 || X[sp].op == 26);
}
static int b_inr(const bspan *b, hu32 j)
{
    return b->id[j][0] < K.nverts && b->id[j][1] < K.nverts && b->id[j][2] < K.nverts;
}
/* would part B take it: a list strip_ok() allows, a triangle to draw in range, a stride,
 * bit 3 armed, the command FIFO off */
static int b_live(int sp, hu32 word)
{
    const bspan *b;
    hu32 j;
    if (!b_span(sp) || !BS[sp].valid)
        return 0;
    b = &BS[sp];
    if (!b->ok || !b->n || !K.stride || !(armed_new(word) & FS_AUTOSTRIP) || K.cf_on)
        return 0;
    for (j = 0; j < b->n; j++)
        if (b_inr(b, j))
            return 1;
    return 0;
}
static int b_part(int sp) { return b_span(sp) && BS[sp].valid && BS[sp].ok; }
/* part A's span_live */
static int a_live(int sp, hu32 word)
{
    return sp >= 0 && sp < nx && sp < MSPAN && X[sp].elig && (armed_new(word) & FS_STRIP) &&
           !K.cf_on;
}

/* ---- the ORACLE: section 4.1 again, from the chip's side and independent of the planner.
 * The setup unit's three PHYSICAL slots with their ages (a START: the triangle in D3D order,
 * ages 0 1 2). A triangle can be one sDrawTriCMD only if exactly one of its vertices is new
 * and the slot it drops is the OLDEST (a strip step: SM_FAN clear) or the SECOND-OLDEST (a
 * fan step: SM_FAN set) - never the newest. With culling on, the chip takes the area sign in
 * slot order, inverted when m (the triangles since sBeginTriCMD) is odd: the same decision as
 * Direct3D's exactly when the permutation from D3D order to the slots has m's parity. And
 * (the 2026-12-24 review) the setup unit sets a triangle up from its slots SORTED by sVy - a
 * vertex's y plus the builder's 0.5 bias - a tie the higher slot first (86Box's
 * voodoo_setup.c): a continuation whose slots sort into another (A, B, C) than the START's
 * slots 0 1 2 (the triangle in D3D order) would get another vertex's start values. A
 * repeated index, `single` (after the S/W guard), no strip open, any other sharing, the
 * wrong parity, another sort or a NaN y: a START, the fan bit as it is. The generator
 * (gen_walk) runs it with no y (noties): it makes index patterns, it predicts nothing ---- */
enum { BW_CONT = 0, BW_REPEAT, BW_SINGLE, BW_OPEN, BW_EDGE, BW_CULL, BW_TIE };
typedef struct {
    int open, single, fan, m, noties;
    hu32 sl[3], ag[3], nage, ti;
    int modes, culls, switches, restarts, repeats, skipped, ties;
} borc;
/* a vertex's sVy, the single the builder writes: y + 0.5 */
static float bo_y(hu32 id)
{
    hvtx v;
    v_get(id, &v);
    return v.y + 0.5f;
}
/* the setup unit's y sort of the vertices in slots sl[0..2] (a strict compare, so a tie
 * keeps the higher slot first): abc = A B C. 1: a y is NaN */
static int bo_sort(const hu32 sl[3], hu32 abc[3])
{
    float y[3];
    int o[3] = { 2, 1, 0 }, i, j, t;
    for (i = 0; i < 3; i++)
        if (isnan(y[i] = bo_y(sl[i])))
            return 1;
    for (i = 1; i < 3; i++)
        for (j = i; j > 0 && y[o[j]] < y[o[j - 1]]; j--) {
            t = o[j];
            o[j] = o[j - 1];
            o[j - 1] = t;
        }
    for (i = 0; i < 3; i++)
        abc[i] = sl[o[i]];
    return 0;
}
static int bo_tied(const hu32 v[3])         /* two of the three on one sVy */
{
    float a = bo_y(v[0]), b = bo_y(v[1]), c = bo_y(v[2]);
    return a == b || b == c || a == c;
}
typedef struct { int start, fan, why, restart; } bstep;
static void bo_open(borc *o) { memset(o, 0, sizeof *o); }
static void bo_start(borc *o, hu32 a, hu32 b, hu32 c)
{
    o->sl[0] = a;
    o->sl[1] = b;
    o->sl[2] = c;
    o->ag[0] = 0;
    o->ag[1] = 1;
    o->ag[2] = 2;
    o->nage = 3;
    o->m = 1;
    o->open = 1;
}
/* 0: a START (why); 1: a strip step, 2: a fan step - slot *r takes vertex *nn */
static int bo_decide(const borc *o, hu32 a, hu32 b, hu32 c, int cull, int *why, hu32 *r, hu32 *nn)
{
    hu32 v[3], in3[3], k, lo = 0, hi = 0, P[3], pos[3] = { 0, 0, 0 };
    int i, j, inv = 0;
    v[0] = a;
    v[1] = b;
    v[2] = c;
    *r = 3;
    *nn = 0;
    if (a == b || b == c || a == c) {
        *why = BW_REPEAT;
        return 0;
    }
    if (o->single) {
        *why = BW_SINGLE;
        return 0;
    }
    if (!o->open) {
        *why = BW_OPEN;
        return 0;
    }
    for (k = 0; k < 3; k++)
        in3[k] = v[k] == o->sl[0] || v[k] == o->sl[1] || v[k] == o->sl[2];
    if (in3[0] + in3[1] + in3[2] != 2) {
        *why = BW_EDGE;
        return 0;
    }
    for (k = 0; k < 3; k++) {
        if (!in3[k])
            *nn = v[k];
        if (o->sl[k] != a && o->sl[k] != b && o->sl[k] != c)
            *r = k;                         /* the slot whose vertex the triangle drops */
    }
    for (k = 1; k < 3; k++) {
        if (o->ag[k] < o->ag[lo])
            lo = k;
        if (o->ag[k] > o->ag[hi])
            hi = k;
    }
    if (*r == hi) {                         /* the chip never drops its newest */
        *why = BW_EDGE;
        return 0;
    }
    for (k = 0; k < 3; k++)
        P[k] = k == *r ? *nn : o->sl[k];
    for (i = 0; i < 3; i++)
        for (k = 0; k < 3; k++)
            if (P[k] == v[i])
                pos[i] = k;
    for (i = 0; i < 3; i++)
        for (j = i + 1; j < 3; j++)
            inv += pos[i] > pos[j];
    if (cull && (inv & 1) != (o->m & 1)) {
        *why = BW_CULL;
        return 0;
    }
    if (!o->noties) {                       /* the slots after the step, sorted, against the START's */
        hu32 s0[3], s1[3];
        if (bo_sort(v, s0) || bo_sort(P, s1) || memcmp(s0, s1, sizeof s0)) {
            *why = BW_TIE;
            return 0;
        }
    }
    *why = BW_CONT;
    return *r == lo ? 1 : 2;
}
/* one in-range triangle in D3D order; big: the S/W guard stops continuation here (a
 * decided CONT is not written - RESTART - and today's tri() draws it: a START, the fan bit
 * kept; and nothing after it continues) */
static void bo_step(borc *o, hu32 a, hu32 b, hu32 c, int cull, int big, bstep *s)
{
    hu32 r, nn;
    int why, dec = bo_decide(o, a, b, c, cull, &why, &r, &nn);
    s->why = why;
    s->restart = dec && big;
    if (dec && !big) {
        int nf = dec == 2;
        s->start = 0;
        s->fan = nf;
        if (nf != o->fan) {
            o->modes++;
            o->switches++;
        }
        o->fan = nf;
        o->sl[r] = nn;
        o->ag[r] = o->nage++;
        o->m++;
        return;
    }
    s->start = 1;
    s->fan = o->fan;
    bo_start(o, a, b, c);
    if (why == BW_REPEAT) {
        o->open = 0;
        o->repeats++;
    }
    if (big)
        o->single = 1;
    o->culls += why == BW_CULL;
    o->ties += why == BW_TIE;
    o->restarts += s->restart;
}

/* ---- index patterns, relative ids in [0, V) ---- */
enum { SH_STRIP, SH_ROT, SH_REV, SH_NAIVE, SH_FAN, SH_FANROT, SH_GRID, SH_YGRID, SH_RANDOM,
       SH_DEGEN, SH_OUT, SH_WALK, SH_NSHAPES };
#define GRID_W 3u                           /* quads a grid row */
/* a walk that asks for every kind of step: continuations the chip can take (strip or fan,
 * wound with its parity or against it), back edges, jumps, repeats, the same triangle again,
 * one vertex shared, an index out of range */
static void gen_walk(hu32 n, hu32 V, int cull, hu32 *ix)
{
    borc o;
    hu32 k;
    bo_open(&o);
    o.noties = 1;                           /* patterns only: the stream is generated as before */
    for (k = 0; k < n; k++) {
        hu32 *t = ix + 3 * k, r = rnd() % 100, lo = 0, hi = 0, mid, q, nn = 0, rot;
        int found = 0, tries;
        bstep s;
        for (q = 1; q < 3; q++) {
            if (o.ag[q] < o.ag[lo])
                lo = q;
            if (o.ag[q] > o.ag[hi])
                hi = q;
        }
        mid = 3u - lo - hi;
        for (tries = 0; tries < 8 && !found; tries++) {
            nn = rnd() % V;
            found = nn != o.sl[0] && nn != o.sl[1] && nn != o.sl[2];
        }
        if (!o.open || !found || r < 10) {                  /* a jump */
            t[0] = rnd() % V;
            t[1] = rnd() % V;
            t[2] = rnd() % V;
        } else if (r < 72) {                                /* the slots with one replaced */
            hu32 drop = r < 42 ? lo : r < 66 ? mid : hi;    /* strip, fan, the newest: no */
            for (q = 0; q < 3; q++)
                t[q] = q == drop ? nn : o.sl[q];
            if (r % 7 == 0 ? !(o.m & 1) : (o.m & 1)) {      /* mostly wound as the chip keeps it */
                hu32 x = t[0];
                t[0] = t[1];
                t[1] = x;
            }
        } else if (r < 79) {                                /* the slots again */
            for (q = 0; q < 3; q++)
                t[q] = o.sl[q];
        } else if (r < 86) {                                /* a repeated index */
            t[0] = o.sl[hi];
            t[1] = nn;
            t[2] = o.sl[hi];
        } else if (r < 92) {                                /* out of range */
            t[0] = o.sl[hi];
            t[1] = o.sl[mid];
            t[2] = V + rnd() % 4;
        } else {                                            /* one vertex shared */
            t[0] = o.sl[hi];
            t[1] = nn;
            t[2] = rnd() % V;
        }
        for (rot = rnd() % 3; rot; rot--) {                 /* a rotation keeps the winding */
            hu32 x = t[0];
            t[0] = t[1];
            t[1] = t[2];
            t[2] = x;
        }
        if (t[0] >= V || t[1] >= V || t[2] >= V) {
            o.open = 0;
            continue;
        }
        bo_step(&o, t[0], t[1], t[2], cull, 0, &s);
    }
}
static void gen(int kind, hu32 n, hu32 V, hu32 *ix)
{
    hu32 k, q;
    if (V < 3)
        V = 3;
    if (kind == SH_WALK) {
        gen_walk(n, V, bcull == 2 || bcull == 3, ix);
        return;
    }
    for (k = 0; k < n; k++) {
        hu32 *t = ix + 3 * k;
        if (kind == SH_FAN || kind == SH_FANROT) {
            t[0] = 0;
            t[1] = k + 1;
            t[2] = k + 2;
        } else if (kind == SH_NAIVE) {                      /* k k+1 k+2: wound against itself */
            t[0] = k;
            t[1] = k + 1;
            t[2] = k + 2;
        } else if (kind == SH_GRID || kind == SH_YGRID) {   /* two triangles a quad, row by row */
            hu32 qd = k / 2, row = qd / GRID_W, col = qd % GRID_W, w1 = GRID_W + 1;
            hu32 tl = row * w1 + col, tr = tl + 1, bl = tl + w1, br = bl + 1;
            if (row == 0) {
                t[0] = (k & 1) ? tr : tl; t[1] = bl; t[2] = (k & 1) ? br : tr;
            } else {
                t[0] = (k & 1) ? tl : bl; t[1] = br; t[2] = (k & 1) ? tr : tl;
            }
        } else if (kind == SH_RANDOM) {
            t[0] = rnd() % V;
            t[1] = rnd() % V;
            t[2] = rnd() % V;
        } else {                                            /* a strip's triangles in D3D order */
            t[0] = (k & 1) ? k + 1 : k;
            t[1] = (k & 1) ? k : k + 1;
            t[2] = k + 2;
        }
        if (kind == SH_ROT || kind == SH_FANROT)
            for (q = k % 3; q; q--) {
                hu32 x = t[0];
                t[0] = t[1];
                t[1] = t[2];
                t[2] = x;
            }
        if (kind == SH_REV) {
            hu32 x = t[0];
            t[0] = t[1];
            t[1] = x;
        }
        if (kind == SH_DEGEN && k % 4 == 3)
            t[1] = t[0];
        for (q = 0; q < 3; q++)
            if (t[q] >= V)
                t[q] %= V;
        if (kind == SH_OUT && k == n / 2)
            t[2] = V + 5;
    }
}
/* fan, fan, strip, strip, strip, fan, strip - each wound as the chip keeps it */
static const hu32 FS8[24] = { 0, 1, 2, 0, 2, 3, 0, 3, 4, 3, 5, 4, 5, 6, 4, 6, 5, 7, 5, 8, 7, 8, 9, 7 };
/* the grid's vertices on a grid: a row's on one y */
static void v_grid(hu32 s, hu32 rows, float cw, float ch)
{
    hu32 r, c;
    for (r = 0; r <= rows; r++)
        for (c = 0; c <= GRID_W; c++) {
            hu32 i = s + r * (GRID_W + 1) + c;
            hvtx v;
            if (i >= K.nverts)
                continue;
            v_get(i, &v);
            v.x = 32.0f + (float)c * cw;
            v.y = 24.0f + (float)r * ch;
            v_put(i, &v);
        }
}

/* ---- proof 1: bit 3 clear (or the value absent) - part A's tree's run, exactly ---- */
static void proof1b(hu32 word, int absent)
{
    hu32 w0 = K.word, a0 = K.absent;
    int i;
    K.word = word;
    K.absent = (hu32)absent;
    cword = absent ? 0xabu : word;
    MK = &K;
    run(1, &K, &SB, 1);
    if (SB.r.blive[0] || SB.r.blive[1] || SB.r.blive[2] || SB.r.blive[3])
        fail("P1_LIVE", "part B sent with bit 3 clear: %u lists", SB.r.blive[0]);
    for (i = 0; i < SB.nlg && i < LGMAX; i++)
        if (SB.lg[i].code == VCR_EV_DD_D3D && (SB.lg[i].a == 53 || SB.lg[i].a == 54))
            fail("P1_LOG", "513 what %u with bit 3 clear: %s", SB.lg[i].a, SB.lg[i].msg);
    if (absent && (SB.r.fs_default != 0x11u || SB.r.d3d_fast != 0x11u))
        fail("P1_DEFAULT", "VCR_FS_DEFAULT %x, armed %x", SB.r.fs_default, SB.r.d3d_fast);
    if (SB.r.d3d_fast != armed_new(absent ? 0x11u : word))
        fail("P1_ARM", "armed %x, want %x", SB.r.d3d_fast, armed_new(absent ? 0x11u : word));
    printf("D %s %x %d %016llx %d %016llx %016llx\n", cname, word, absent, h_trace(&SB), SB.n,
           h_res2(&SB.r), h_log(&SB));
    ST.p1++;
    if (have_pa) {
        ST.p1_pa++;
        run(2, &K, &SP, 2);
        printf("E %s %x %d %016llx %d %016llx %016llx\n", cname, word, absent, h_trace(&SP), SP.n,
               h_res2(&SP.r), h_log(&SP));
        cmp_run(&SP, &SB, "P1_TRACE", "P1_RES", "P1_LOG", "part A's tree");
    }
    if (have_base && (absent || !(word & (FS_STRIP | FS_AUTOSTRIP)))) {
        ST.p1_base++;
        run(0, &K, &SA, 0);
        cmp_run(&SA, &SB, "P1_BASE", "P1_BASE", "P1_BASE", "the base tree");
    }
    K.word = w0;
    K.absent = a0;
}

/* sSetupMode writes outside a state send, per span - the model's rule */
static int SPM[MSPAN];
static void span_modes(const snap *s)
{
    int i, span = -1, next_x = 0, in_state = 0;
    memset(SPM, 0, sizeof SPM);
    for (i = 0; i < s->n && i < TRMAX; i++) {
        const tr_ent *e = &s->t[i];
        if (e->k == T_C) {
            next_x = e->off < 2 ? (int)MK->xstart[e->off] : 0;
            continue;
        }
        if (e->k == T_M) {
            span = next_x < MSPAN ? next_x : -1;
            next_x++;
            continue;
        }
        if (e->k != T_W && e->k != T_D)
            continue;
        if (e->off == V3D_FBZCOLORPATH) {
            in_state = 1;
        } else if (e->off == V3D_SSETUPMODE) {
            if (in_state)
                in_state = 0;
            else if (span >= 0)
                SPM[span]++;
        }
    }
}

/* ---- proof 2: bit 3 set - the same triangles, each where the oracle puts it ---- */
static void proof2b(hu32 word, const char *count_name)
{
    hu32 w0 = K.word, armed = armed_new(word);
    int i, sp, ti, gave, guard = !(armed & FS_NOGUARD), bit2 = (armed & FS_STRIP) != 0;
    int any_b = 0, any_a = 0, pbad = 0, sbad = 0;
    long b_tris = 0, b_starts = 0, b_conts = 0, b_modes = 0, b_culls = 0, b_ref = 0;
    long bl_spans = 0, bl_tris = 0, bl_cmds = 0, bl_big = 0;
    long al_spans = 0, al_tris = 0, al_cmds = 0, al_big = 0;
    K.word = word;
    K.absent = 0;
    cword = word;
    MK = &K;
    run(1, &K, &SB, 1);                     /* bit 3 (and bit 2 where the word has it) */
    K.word = word & ~FS_BITS;
    run(1, &K, &SC, 2);                     /* the three-vertex stream, this tree */
    K.word = word;
    gave = SB.r.give_ups || SC.r.give_ups;
    ST.p2++;
    ST.bgave += gave;
    ST.bgave_live += gave && SB.r.blive[0];
    for (sp = 0; sp < nx && sp < MSPAN; sp++) {
        if (b_span(sp) && !BS[sp].valid)
            fail("HARNESS", "span %d (op %u): its triangles were not recorded", sp, X[sp].op);
        any_b |= b_live(sp, word);
        any_a |= a_live(sp, word);
    }
    if (SB.r.d3d_fast != armed)
        fail("P2_ARM", "armed %x, want %x", SB.r.d3d_fast, armed);
    if (SB.r.pk3 || SC.r.pk3)
        fail("P2_CF", "the command FIFO was called");
    if (!any_b) {                           /* no list for part B: bit 3 changes nothing */
        ST.p2_pa++;
        if (have_pa) {
            run(2, &K, &SP, 0);
        } else {
            K.word = word & ~FS_AUTOSTRIP;
            run(1, &K, &SP, 0);
            K.word = word;
        }
        if (!same_trace(&SP, &SB) || !same_counts(&SP.r, &SB.r))
            fail("P2_PA", "no list for part B, yet the stream is not %s", have_pa ?
                 "part A's tree's with the same word" : "this tree's with bit 3 clear");
    }
    model(&SB, &MB);
    model(&SC, &MA);
    if (MA.bad || MB.bad)
        fail("P2_MODEL", "a vertex without x/y, or outside a command: %d %d", MA.bad, MB.bad);
    if (MB.payload != (int)SB.r.payload)
        fail("P2_PAYLOAD", "payload %u counted, %d written", SB.r.payload, MB.payload);
    if ((SC.r.d3d_fast || K.prof_on) && MA.payload != (int)SC.r.payload)
        fail("P2_PAYLOAD", "reference payload %u counted, %d written", SC.r.payload, MA.payload);
    /* the 513 what 51-54 lines: 54 once, 52 with bit 2, 53 when part B sent, 51 when A did */
    {
        int n51 = 0, n52 = 0, n53 = 0, n54 = 0;
        char want[160];
        for (i = 0; i < SB.nlg && i < LGMAX; i++) {
            const hlog *e = &SB.lg[i];
            if (e->code != VCR_EV_DD_D3D || e->a < 51 || e->a > 54)
                continue;
            if (strcmp(e->msg, e->full) || strlen(e->full) > 95)
                fail("P2_LOG", "a line the ring cuts: %s", e->full);
            if (e->a == 52 || e->a == 54) {
                if (e->a == 52)
                    n52++;
                else
                    n54++;
                if (e->b != SB.r.d3d_fast || e->c != word || e->d != (hu32)guard)
                    fail("P2_LOG", "%u: %x %x %u", e->a, e->b, e->c, e->d);
                if (e->a == 54) {
                    snprintf(want, sizeof want, "armed: D3DFastSetup bit 3 - autostrip of indexed "
                             "lists, S/W guard %s", guard ? "on" : "OFF (test only)");
                    if (strcmp(e->full, want))
                        fail("P2_LOG", "54 says \"%s\"", e->full);
                }
            } else if (e->a == 51) {
                n51++;
                if (e->c != SB.r.live[1] || e->d != SB.r.live[2])
                    fail("P2_LOG", "51: %u %u", e->c, e->d);
            } else {
                n53++;
                snprintf(want, sizeof want, "context 4 part B sent: %u tris -> %u vertices, %u "
                         "lists, %u S/W trips", SB.r.blive[1], SB.r.blive[2], SB.r.blive[0],
                         SB.r.blive[3]);
                if (e->b != 4 || e->c != SB.r.blive[1] || e->d != SB.r.blive[2] || strcmp(e->full, want))
                    fail("P2_LOG", "53: %u %u %u \"%s\"", e->b, e->c, e->d, e->full);
            }
        }
        if (n54 != 1 || n52 != bit2 || n51 != (SB.r.live[0] != 0) || n53 != (SB.r.blive[0] != 0))
            fail("P2_LOG", "lines 51-54: %d %d %d %d (want %d %d %d 1)", n51, n52, n53, n54,
                 SB.r.live[0] != 0, bit2, SB.r.blive[0] != 0);
    }
    if (gave) {                             /* the engine given up part-way: once, and off */
        if (SB.r.give_ups > 1 || SC.r.give_ups > 1 || !SB.r.give_ups != !!SB.r.g2d_ok ||
            !SC.r.give_ups != !!SC.r.g2d_ok)
            fail("P2_STALL", "%u/%u give-ups, engine %u/%u", SB.r.give_ups, SC.r.give_ups,
                 SB.r.g2d_ok, SC.r.g2d_ok);
        if ((MB.final_mode & SM_FAN) && SB.r.prepared)
            fail("P2_STALL", "the fan bit left on and the walk still prepared");
        goto done;
    }
    for (i = 0; i < MA.ntri && i < MTRI; i++)
        if (!MA.tri[i].start || (MA.tri[i].raw & SM_FAN)) {
            fail("P2_REF", "the three-vertex stream continued a triangle (%d)", i);
            break;
        }
    if (MA.fan_marks || MA.mode_writes)
        fail("P2_REF", "the three-vertex stream wrote sSetupMode outside a state send");
    if (MB.fan_marks)
        fail("P2_FAN", "sSetupMode's fan bit on at %d command or call boundaries", MB.fan_marks);
    if (MA.ntri != MB.ntri) {
        fail("P2_TRIS", "%d triangles; the three-vertex stream %d", MB.ntri, MA.ntri);
    } else {
        for (i = 0; i < MA.ntri && i < MTRI; i++)
            if (!same_tri(&MA.tri[i], &MB.tri[i])) {
                fail("P2_TRIS", "triangle %d (span %d): drawn %d/%d mode %x/%x", i, MB.tri[i].span,
                     MB.tri[i].drawn, MA.tri[i].drawn, MB.tri[i].mode, MA.tri[i].mode);
                break;
            }
    }
    if (SB.r.tris != SC.r.tris)
        fail("P2_TRIS", "%u triangles counted, %u in the three-vertex stream", SB.r.tris, SC.r.tris);
    if (MB.cmds > MA.cmds)
        fail("P2_CMDS", "%d vertex commands, more than the three-vertex stream's %d", MB.cmds, MA.cmds);
    if ((hu32)MB.cmds != 3u * (SB.r.tris - SB.r.live[1] - SB.r.blive[1]) + SB.r.live[2] + SB.r.blive[2])
        fail("P2_CMDS", "%d vertex commands, %u tris, part A %u/%u, part B %u/%u", MB.cmds,
             SB.r.tris, SB.r.live[1], SB.r.live[2], SB.r.blive[1], SB.r.blive[2]);
    /* each span's triangles: START or CONT and the fan bit - part B's where the oracle puts
     * them, part A's where part A does, the rest STARTs with SM_FAN clear - and its
     * sSetupMode writes */
    span_modes(&SB);
    ti = 0;
    for (sp = 0; sp < nx && sp < MSPAN; sp++) {
        int lb = b_live(sp, word), la = a_live(sp, word);
        int fanop = X[sp].op == 21 || X[sp].op == 22 || X[sp].op == 23, formed = 0, want_modes = 0;
        long starts = 0, conts = 0;
        borc o;
        bo_open(&o);
        for (; ti < MB.ntri && ti < MTRI && MB.tri[ti].span == sp; ti++) {
            const mtri *t = &MB.tri[ti];
            int want = 1, wfan = 0;
            formed++;
            if (t->start)
                starts++;
            else
                conts++;
            /* the y sort: every triangle set up from the three-vertex stream's (A, B, C) - but
             * part A's, whose continuations predate the rule (counted, not failed) */
            if (MA.ntri == MB.ntri && !same_sort(t, &MA.tri[ti])) {
                if (la) {
                    ST.asort++;
                } else if (!sbad) {
                    fail("P2_SORT", "span %d (op %u) triangle %d (%s): set up from another (A, B, C) "
                         "than the three-vertex stream's", sp, X[sp].op, t->j,
                         t->start ? "START" : "CONT");
                    sbad = 1;
                }
            }
            if (lb) {
                const bspan *b = &BS[sp];
                bstep s;
                while (o.ti < b->n && !b_inr(b, o.ti)) {    /* skipped, as tri() skips it */
                    o.open = 0;
                    o.skipped++;
                    o.ti++;
                }
                if (o.ti >= b->n) {         /* the chip set up a triangle the list has not */
                    if (!pbad)
                        fail("P2_TRIS", "span %d: more triangles than it has in range", sp);
                    pbad = 1;
                    continue;
                }
                bo_step(&o, b->id[o.ti][0], b->id[o.ti][1], b->id[o.ti][2], (int)b->cull,
                        guard && t->big, &s);
                if (!s.start && bo_tied(b->id[o.ti]))
                    ST.btie_cont++;         /* continued with two on one y: the slot order kept */
                o.ti++;
                want = s.start;
                wfan = s.fan;
                if (!t->start) {
                    ST.bcont++;
                    ST.bfan_cont += (t->raw & SM_FAN) != 0;
                    if (t->mode & SM_CULL) {
                        ST.bcull_drawn += t->drawn;
                        ST.bculled += !t->drawn;
                    }
                }
            } else if (la) {
                want = t->j == 0 || (guard && t->big);
                wfan = fanop;
            }
            if (!pbad && t->start != want) {
                fail(guard && t->big && !t->start ? "P2_GUARD" : "P2_PATTERN",
                     "span %d (op %u) triangle %d: %s, want %s", sp, X[sp].op, t->j,
                     t->start ? "START" : "CONT", want ? "START" : "CONT");
                pbad = 1;
            }
            if (!pbad && ((t->raw & SM_FAN) != 0) != wfan) {
                fail("P2_MODE", "span %d (op %u) triangle %d: fan bit %d, want %d", sp, X[sp].op,
                     t->j, (t->raw & SM_FAN) != 0, wfan);
                pbad = 1;
            }
        }
        if (lb) {
            while (o.ti < BS[sp].n) {       /* the rest of the list: skipped ones break it */
                if (!b_inr(&BS[sp], o.ti))
                    o.skipped++;
                o.ti++;
            }
            want_modes = o.modes + (o.fan != 0);    /* the switches, and SM_FAN put back */
        } else if (la && fanop && formed) {
            want_modes = 2;                 /* part A's fan: the bit, then put back */
        }
        if (!pbad && SPM[sp] != want_modes) {
            fail("P2_MODE", "span %d (op %u): %d sSetupMode writes, want %d", sp, X[sp].op, SPM[sp],
                 want_modes);
            pbad = 1;
        }
        if (b_part(sp)) {
            b_tris += formed;
            b_starts += starts;
            b_conts += conts;
            b_modes += lb ? want_modes : 0;
            b_culls += o.culls;
        } else if (b_span(sp) && BS[sp].valid) {
            b_ref += formed;
            ST.brefused += formed > 0;
        }
        if (lb && formed) {
            bl_spans++;
            bl_tris += formed;
            bl_cmds += MB.span_cmds[sp];
            bl_big += MB.span_big[sp];
            ST.bswitch += o.switches;
            ST.bcull_starts += o.culls;
            ST.brestart += o.restarts;
            ST.brepeat += o.repeats;
            ST.btie += o.ties;
            ST.bskipped += o.skipped;
        }
        if (la && formed) {
            al_spans++;
            al_tris += formed;
            al_cmds += MB.span_cmds[sp];
            al_big += MB.span_big[sp];
        }
    }
    if (ti < MB.ntri && ti < MTRI)
        fail("P2_TRIS", "triangle %d is in span %d, outside the commands", ti, MB.tri[ti].span);
    /* the census counts what was sent, and 53 (and 51) say it */
    if (!K.cf_on && (SB.r.au[0] != (hu32)b_tris || SB.r.au[1] != (hu32)b_starts ||
                     SB.r.au[2] != (hu32)b_conts || SB.r.au[3] != (hu32)b_modes ||
                     SB.r.au[4] != (hu32)b_culls || SB.r.au[5] != (hu32)b_ref))
        fail("P2_CENSUS", "part B census %u tris %u/%u starts/conts %u modes %u culls %u refused; "
             "the lists sent %ld %ld/%ld %ld %ld %ld", SB.r.au[0], SB.r.au[1], SB.r.au[2], SB.r.au[3],
             SB.r.au[4], SB.r.au[5], b_tris, b_starts, b_conts, b_modes, b_culls, b_ref);
    if (SB.r.blive[0] != (hu32)bl_spans || SB.r.blive[1] != (hu32)bl_tris ||
        SB.r.blive[2] != (hu32)bl_cmds || SB.r.blive[3] != (hu32)(guard ? bl_big : 0))
        fail("P2_CENSUS", "53 says %u lists %u tris %u vertices %u trips; sent %ld %ld %ld, %ld big",
             SB.r.blive[0], SB.r.blive[1], SB.r.blive[2], SB.r.blive[3], bl_spans, bl_tris, bl_cmds,
             bl_big);
    if (bit2 && !K.cf_on && ((long)SB.r.st[1] != al_tris || (long)SB.r.st[2] != al_cmds))
        fail("P2_CENSUS", "part A census %u tris %u vertices, its primitives sent %ld %ld",
             SB.r.st[1], SB.r.st[2], al_tris, al_cmds);
    if ((long)SB.r.live[0] != al_spans || (long)SB.r.live[1] != al_tris ||
        (long)SB.r.live[2] != al_cmds || (long)SB.r.live[3] != (guard ? al_big : 0))
        fail("P2_CENSUS", "51 says %u prims %u tris %u vertices %u trips; sent %ld %ld %ld, %ld big",
             SB.r.live[0], SB.r.live[1], SB.r.live[2], SB.r.live[3], al_spans, al_tris, al_cmds,
             al_big);
    if (memcmp(SB.r.cs_cmds, SC.r.cs_cmds, sizeof SB.r.cs_cmds) ||
        memcmp(SB.r.cs_tris, SC.r.cs_tris, sizeof SB.r.cs_tris))
        fail("P2_CENSUS", "the families' commands or triangles differ from the three-vertex stream");
    if (!any_a && !any_b && !same_trace(&SB, &SC))
        fail("P2_REFUSED", "nothing for parts A or B, yet the stream is not the three-vertex one");
    ST.blive += SB.r.blive[0];
    ST.alive += SB.r.live[0];
    ST.both += SB.r.blive[0] && SB.r.live[0];
    ST.btrips += SB.r.blive[3];
    if (count_name) {
        char pat[256];
        int np = 0;
        for (i = 0; i < MB.ntri && i < MTRI && np < 255; i++)
            pat[np++] = MB.tri[i].start ? 'S' : 'C';
        pat[np] = 0;
        printf("COUNT %s %x %d %d %d %u %u %s\n", count_name, word, MA.cmds, MB.cmds,
               MB.mode_writes, SB.r.payload, SC.r.payload, pat);
    }
done:
    K.word = w0;
}

/* 'quick' (the mutation tests): the words that tell the parts apart - none, bit 2, NOGUARD
 * with it, every bit but 3; bit 3 alone, with the credit, without the guard, with bit 2, all */
static int quick;
static const hu32 P1Q[] = { 0x00, 0x15, 0x115, 0xfffffff7u };
static const hu32 P2Q[] = { 0x19, 0x1b, 0x119, 0x1d, 0xffffffffu };
static void all_words(void)
{
    int i;
    proof1b(0, 1);
    for (i = 0; i < (quick ? (int)(sizeof P1Q / sizeof P1Q[0]) : NP1); i++)
        proof1b(quick ? P1Q[i] : P1W[i], 0);
    for (i = 0; i < (quick ? (int)(sizeof P2Q / sizeof P2Q[0]) : NP2); i++)
        proof2b(quick ? P2Q[i] : P2W[i], NULL);
}
/* a part A primitive (part A's prim()) */
static void prim(hu32 op, hu32 s, hu32 n)
{
    hu32 ix[64], j;
    for (j = 0; j < n + 2 && j < 64; j++)
        ix[j] = j;
    if (op == 19 || op == 21)
        b_sf(op, s, n);
    else if (op == 20 || op == 22)
        b_ix(op, s, n, ix);
    else
        b_imm(n, ix);
}

/* ---- the streams ---- */
/* every shape, IL and IL2, 0-2 stages, every cull mode */
static void t_shapes(void)
{
    int kind;
    hu32 il2, st, cull;
    char nm[80];
    for (kind = 0; kind < SH_NSHAPES; kind++) for (il2 = 0; il2 < 2; il2++)
      for (st = 0; st < 3; st++) for (cull = 0; cull < 4; cull++) {
        hu32 n = 1 + (hu32)(kind * 7 + (int)st * 3 + (int)cull * 5 + (int)il2 * 11) % 33, V = 40;
        hu32 s = il2 ? 3 + cull : 0;
        bb_begin(V + s, (st & 1) ? 44 : 40, st);
        v_random(0);
        if (kind == SH_YGRID)
            v_grid(s, 6, 24.0f, 16.0f);
        bb_rs(22, cull);
        gen(kind, n, V, IX);
        if (il2)
            bb_il2(s, n, IX);
        else
            bb_il(n, IX);
        b_end();
        K.period = n % 3 == 0 ? 0 : n % 3 == 1 ? 3 : 7;
        K.prof_on = (n & 2) != 0;
        snprintf(nm, sizeof nm, "shape%d-%s-n%u-st%u-cull%u", kind, il2 ? "il2" : "il", n, st, cull);
        cname = nm;
        all_words();
      }
}
/* a big S/W or T/W at vertex j of a strip, a fan and a fan turning into a strip (IL2), and
 * at the edge of the guard */
static void t_guard(void)
{
    static const float vals[] = { 257.0f, -300.0f, 256.0f, 255.75f, 1.0e30f, -256.0f };
    hu32 shp, j, st, kind;
    char nm[80];
    for (shp = 0; shp < 3; shp++) for (st = 1; st < 3; st++) for (kind = 0; kind < 8; kind++)
      for (j = 0; j < 10; j++) {
        if (kind == 7 && st < 2)
            continue;
        bb_begin(12, 40, st);
        v_random(0);
        if (kind < 6) {
            v_s0(j + (shp == 2), vals[kind]);
        } else if (kind == 6) {
            hvtx v;
            v_get(j + (shp == 2), &v);
            v.u0 = NAN;
            v.u1 = NAN;
            v_put(j + (shp == 2), &v);
        } else {
            v_t1(j + (shp == 2), 400.0f);
        }
        bb_rs(22, 3);
        if (shp == 2) {
            bb_il2(1, 8, FS8);
        } else {
            gen(shp ? SH_FAN : SH_STRIP, 6, 10, IX);
            bb_il(6, IX);
        }
        b_end();
        snprintf(nm, sizeof nm, "guard-%u-st%u-kind%u-v%u", shp, st, kind, j);
        cname = nm;
        all_words();
      }
}
/* the refusals: flat, wireframe, point; out of range (every triangle, the first, the last);
 * the command FIFO on; n = 0; no vertices; then the states put back */
static void t_refused(void)
{
    hu32 r, il2;
    char nm[64];
    for (il2 = 0; il2 < 2; il2++) for (r = 0; r < 9; r++) {
        hu32 n = r == 7 ? 0 : 6, s = il2 ? 2 : 0;
        bb_begin(r == 8 ? 0 : 12, r == 8 ? 0 : 40, 1);
        v_random(0);
        if (r == 0) bb_rs(9, 1);            /* D3DSHADE_FLAT */
        if (r == 1) bb_rs(8, 2);            /* D3DFILL_WIREFRAME */
        if (r == 2) bb_rs(8, 1);            /* D3DFILL_POINT */
        gen(SH_STRIP, 6, 9, IX);
        if (r == 3) {
            hu32 q;
            for (q = 0; q < 6; q++)
                IX[3 * q + 1] = 20;         /* every triangle out of range */
        }
        if (r == 4)
            IX[0] = 30;                     /* the first */
        if (r == 5)
            IX[17] = 30;                    /* the last */
        if (il2)
            bb_il2(s, n, IX);
        else
            bb_il(n, IX);
        b_end();
        K.cf_on = r == 6;
        snprintf(nm, sizeof nm, "refused-%s-r%u", il2 ? "il2" : "il", r);
        cname = nm;
        all_words();
    }
    /* Gouraud and solid again after flat and wireframe: part B takes the lists again */
    bb_begin(12, 40, 2);
    v_random(0);
    gen(SH_FAN, 5, 9, IX);
    bb_rs(9, 1);
    bb_il(5, IX);
    bb_rs(9, 2);
    bb_il(5, IX);
    bb_rs(8, 2);
    bb_il2(1, 5, IX);
    bb_rs(8, 3);
    bb_il2(1, 5, IX);
    b_end();
    cname = "refused-then-taken";
    all_words();
}
/* sequences: lists between part A's primitives and plain lists, two lists that would join
 * (each command opens the strip again), cull changes, the texture off, fog, two calls */
static void t_sequences(void)
{
    hu32 st;
    char nm[64];
    for (st = 0; st < 3; st++) {
        bb_begin(40, 40, st);
        v_random(0);
        bb_rs(22, 2);
        prim(21, 0, 5);
        gen(SH_FAN, 6, 20, IX);
        bb_il(6, IX);
        prim(19, 2, 5);
        gen(SH_STRIP, 3, 20, IX);
        bb_il(3, IX);
        { hu32 q; for (q = 0; q < 9; q++) IX[q] += 3; }
        bb_il(3, IX);                       /* the strip's next three: a new command */
        b_list(1, 2);
        bb_il2(4, 8, FS8);
        prim(22, 3, 4);
        bb_rs(22, 1);
        gen(SH_NAIVE, 7, 20, IX);
        bb_il(7, IX);
        bb_rs(1, 0);                        /* the texture off: the state changes between */
        gen(SH_WALK, 20, 20, IX);
        bb_il2(3, 20, IX);
        bb_rs(28, 1);                       /* vertex fog */
        gen(SH_GRID, 12, 20, IX);
        bb_il(12, IX);
        prim(23, 0, 3);
        b_call();
        gen(SH_FAN, 4, 20, IX);
        bb_il(4, IX);
        bb_rs(22, 3);
        prim(21, 2, 4);
        gen(SH_ROT, 9, 20, IX);
        bb_il2(5, 9, IX);
        prim(19, 5, 3);
        b_end();
        K.period = st == 1 ? 3 : 0;
        snprintf(nm, sizeof nm, "sequence-st%u", st);
        cname = nm;
        all_words();
    }
}
/* the numbers the test reads: STARTs, CONTs, vertex commands, mode writes */
static void t_counts(void)
{
    static const struct { const char *name; int shape; hu32 n, il2; int bigv, cull, flat; } c[] = {
        { "il-strip6", SH_STRIP, 6, 0, -1, 3, 0 },     { "il-fan6", SH_FAN, 6, 0, -1, 3, 0 },
        { "il2-strip6", SH_STRIP, 6, 1, -1, 3, 0 },    { "il-rot6", SH_ROT, 6, 0, -1, 3, 0 },
        { "il-rev6", SH_REV, 6, 0, -1, 3, 0 },         { "il-naive6", SH_NAIVE, 6, 0, -1, 3, 0 },
        { "il-naive6-nocull", SH_NAIVE, 6, 0, -1, 1, 0 },
        { "il-grid12", SH_GRID, 12, 0, -1, 3, 0 },     { "il-strip6-big4", SH_STRIP, 6, 0, 4, 3, 0 },
        { "il-fan5-big0", SH_FAN, 5, 0, 0, 3, 0 },     { "il-fan5-big4", SH_FAN, 5, 0, 4, 3, 0 },
        { "il-strip6-flat", SH_STRIP, 6, 0, -1, 3, 1 },{ "il-degen8", SH_DEGEN, 8, 0, -1, 3, 0 },
        { "il-out7", SH_OUT, 7, 0, -1, 3, 0 },         { "il-strip1", SH_STRIP, 1, 0, -1, 3, 0 },
        { "il-fanstrip8", -1, 8, 0, -1, 3, 0 },        { "il2-fanstrip8", -1, 8, 1, -1, 3, 0 },
    };
    int i;
    for (i = 0; i < (int)(sizeof c / sizeof c[0]); i++) {
        hu32 s = c[i].il2 ? 3 : 0;
        bb_begin(16 + s, 40, 2);
        v_random(0);
        if (c[i].bigv >= 0)
            v_s0((hu32)c[i].bigv + s, 300.0f);
        if (c[i].flat)
            bb_rs(9, 1);
        if (c[i].cull != 3)
            bb_rs(22, (hu32)c[i].cull);
        if (c[i].shape >= 0)
            gen(c[i].shape, c[i].n, 16, IX);
        else
            memcpy(IX, FS8, sizeof FS8);
        if (c[i].il2)
            bb_il2(s, c[i].n, IX);
        else
            bb_il(c[i].n, IX);
        b_end();
        cname = c[i].name;
        proof2b(0x19, c[i].name);
        proof2b(0x119, c[i].name);
        proof2b(0x1d, c[i].name);
        proof1b(0x11, 0);
        proof1b(0x15, 0);
        proof1b(0, 1);
    }
    /* a strip split over two commands: the second opens again */
    bb_begin(16, 40, 2);
    v_random(0);
    gen(SH_STRIP, 6, 16, IX);
    bb_il(3, IX);
    bb_il(3, IX + 9);
    b_end();
    cname = "il-split3-3";
    proof2b(0x19, "il-split3-3");
    /* part A's fan, a fan list, part A's strip: each part with its own bit */
    bb_begin(16, 40, 2);
    v_random(0);
    prim(21, 0, 4);
    gen(SH_FAN, 4, 16, IX);
    bb_il(4, IX);
    prim(19, 0, 4);
    b_end();
    cname = "mix-a-b";
    proof2b(0x19, "mix-a-b");
    proof2b(0x1d, "mix-a-b");
}
/* a chip that stops: at every write of a stream of lists and part A's primitives. The
 * fan-strip list again at the end of the LAST call: a walk given up there is the walk whose
 * `prepared` the run reports, so a fan bit left on by a lost mode switch shows (P2_STALL) */
static void stall_stream(void)
{
    bb_begin(16, 40, 2);
    v_random(0);
    gen(SH_FAN, 4, 8, IX);
    bb_il(4, IX);
    gen(SH_STRIP, 4, 8, IX);
    bb_il2(2, 4, IX);
    bb_il(8, FS8);
    prim(21, 0, 3);
    b_list(2, 2);
    b_call();
    gen(SH_FAN, 3, 6, IX);
    bb_il(3, IX);
    bb_il2(1, 8, FS8);
    b_end();
}
static void t_stalls(void)
{
    hu32 at, total;
    int i;
    char nm[64];
    stall_stream();
    K.period = 3;
    K.word = 0x11;
    MK = &K;
    run(1, &K, &SB, 1);
    total = 0;
    for (i = 0; i < SB.n && i < TRMAX; i++)
        total += SB.t[i].k == T_W;
    for (at = 1; at <= total + 1; at++) {
        K.stall_at = at;
        snprintf(nm, sizeof nm, "stall-at%u", at);
        cname = nm;
        proof1b(0x11, 0);
        proof1b(0x15, 0);
        proof2b(0x19, NULL);
        proof2b(0x1b, NULL);
        proof2b(0x1d, NULL);
        proof2b(0x119, NULL);
    }
    K.stall_at = 0;
}
/* random streams: lists of every shape, every other family, render states, truncation */
static void t_random(int ncases)
{
    int k;
    char nm[64];
    for (k = 0; k < ncases; k++) {
        hu32 ncmd, call, j, ncalls = 1 + (rnd() % 4 == 0);
        bb_begin(8 + rnd() % 56, rnd() % 4 == 0 ? 44 : 40, rnd() % 3);
        v_random(1);
        for (call = 0; call < ncalls; call++) {
            if (call)
                b_call();
            ncmd = 1 + rnd() % 8;
            for (j = 0; j < ncmd; j++) {
                hu32 r = rnd() % 100, n = rnd() % 25, s, q, ix[3 * 9 + 2];
                s = rnd() % 10 < 9 && K.nverts > n + 2 ? rnd() % (K.nverts - n - 1) : rnd() % 64;
                for (q = 0; q < 3 * 9 + 2; q++)
                    ix[q] = rnd() % 10 == 0 ? rnd() % 70 : rnd() % (K.nverts > s ? K.nverts - s : 1);
                if (r < 15) {
                    static const hu32 st[] = { 22, 22, 9, 9, 8, 1, 28, 7 };
                    hu32 which = st[rnd() % 8], v;
                    if (which == 22) v = rnd() % 4;
                    else if (which == 9) v = rnd() % 10 == 0 ? 1 : 2;
                    else if (which == 8) v = rnd() % 12 == 0 ? 1 + rnd() % 2 : 3;
                    else if (which == 1) v = rnd() % 3 ? 5 : 0;
                    else v = rnd() % 2;
                    bb_rs(which, v);
                } else if (r < 45) {
                    gen((int)(rnd() % SH_NSHAPES), n, K.nverts + (rnd() % 8 == 0), IX);
                    bb_il(n, IX);
                } else if (r < 65) {
                    hu32 b0 = rnd() % 8, V = K.nverts > b0 ? K.nverts - b0 : 3;
                    gen((int)(rnd() % SH_NSHAPES), n, V + (rnd() % 8 == 0), IX);
                    bb_il2(b0, n, IX);
                } else if (r < 72) {
                    b_sf(19, s, n % 9);
                } else if (r < 78) {
                    b_sf(21, s, n % 9);
                } else if (r < 82) {
                    b_ix(rnd() % 2 ? 20 : 22, s % 8, n % 9, ix);
                } else if (r < 86) {
                    b_imm(n % 7, ix);
                } else if (r < 92) {
                    b_list(s, n % 4);
                } else {
                    gen(SH_RANDOM, n, K.nverts + 2, IX);
                    bb_il(n, IX);
                }
            }
            if (rnd() % 20 == 0 && bn > 4)
                bn -= 1 + rnd() % 5;        /* a stream that ends inside a command */
        }
        b_end();
        K.period = (hu32)(k % 3 == 0 ? 0 : k % 3 == 1 ? 3 : 7);
        K.prof_on = (k >> 1) & 1;
        K.cf_on = k % 29 == 0;
        snprintf(nm, sizeof nm, "random-%d", k);
        cname = nm;
        proof1b(0, 1);
        proof1b(P1W[k % NP1], 0);
        proof1b(P1W[(k * 7 + 3) % NP1], 0);
        proof2b(0x19, NULL);
        proof2b(P2W[k % NP2], NULL);
        proof2b(P2W[(k * 5 + 1) % NP2], NULL);
    }
    K.cf_on = 0;
    K.prof_on = 0;
}

/* ties (the 2026-12-24 review): lists with vertices on one y. The setup unit sorts a
 * triangle's three vertices by sVy and breaks a tie by the slot, so a continuation that leaves
 * a tied pair in the other slot order than a START's is set up from another (A, B, C): the
 * planner STARTs it (VCR_ST_WHY_TIE), the oracle too (BW_TIE), and the model checks every
 * triangle's (A, B, C) against the three-vertex stream's (P2_SORT). Proof 2 only - bit 3 clear
 * is proof 1's, whose streams carry the y-grid already - so no D line, and the rng put back:
 * every other stream is as it was */
static void v_xy(hu32 i, float x, float y)
{
    hvtx v;
    v_get(i, &v);
    v.x = x;
    v.y = y;
    v_put(i, &v);
}
/* a band at `s`: n + 2 vertices, the even ones on row y0, the odd ones on row y1 (a strip's
 * triangles each have two on one row) */
static void v_band(hu32 s, hu32 n, float y0, float y1)
{
    hu32 i;
    for (i = 0; i < n + 2; i++)
        v_xy(s + i, 32.0f + 12.0f * (float)(i / 2), (i & 1) ? y1 : y0);
}
/* the tied fan at `s`: the pivot on the first rim vertex's y; rim pairs on one y at both
 * parities - (3,4) kept in slot order by the fan steps, (4,5) not */
static void v_tfan(hu32 s)
{
    static const float xy[8][2] = { { 100, 100 }, { 160, 100 }, { 150, 130 }, { 120, 150 },
                                    { 80, 150 },  { 50, 150 },  { 40, 110 },  { 60, 70 } };
    hu32 i;
    for (i = 0; i < 8; i++)
        v_xy(s + i, xy[i][0], xy[i][1]);
}
static void t_ties(void)
{
    static const hu32 W[] = { 0x19, 0x1d, 0x119 };
    hu32 rng0 = rng, k, i, il2;
    char nm[80];
    /* named (COUNT): a quad grid on rows of one y, IL and IL2 */
    for (il2 = 0; il2 < 2; il2++) {
        hu32 s = il2 ? 3 : 0;
        bb_begin(16 + s, 40, 2);
        v_random(0);
        v_grid(s, 2, 24.0f, 16.0f);
        gen(SH_GRID, 12, 16, IX);
        if (il2)
            bb_il2(s, 12, IX);
        else
            bb_il(12, IX);
        b_end();
        cname = il2 ? "ytie-grid12-il2" : "ytie-grid12";
        for (i = 0; i < 3; i++)
            proof2b(W[i], cname);
    }
    /* a band strip, culling on and off */
    for (k = 0; k < 2; k++) {
        bb_begin(16, 40, 2);
        v_random(0);
        v_band(0, 8, 40.0f, 72.0f);
        if (k)
            bb_rs(22, 1);
        gen(SH_STRIP, 8, 16, IX);
        bb_il(8, IX);
        b_end();
        cname = k ? "ytie-band8-nocull" : "ytie-band8";
        for (i = 0; i < 3; i++)
            proof2b(W[i], cname);
    }
    /* the tied fan */
    bb_begin(16, 40, 2);
    v_random(0);
    v_tfan(0);
    gen(SH_FAN, 6, 16, IX);
    bb_il(6, IX);
    b_end();
    cname = "ytie-fan6";
    for (i = 0; i < 3; i++)
        proof2b(W[i], cname);
    /* the bias makes two y's one: 2^23 + 1 and 2^23 + 2 are one sVy (2^23 + 2), so a band
     * whose odd row alternates the two ties where the raw y's do not */
    bb_begin(16, 40, 2);
    v_random(0);
    v_band(0, 8, 8388640.0f, 8388609.0f);
    for (i = 3; i < 10; i += 4)
        v_xy(i, 32.0f + 12.0f * (float)(i / 2), 8388610.0f);
    gen(SH_STRIP, 8, 16, IX);
    bb_il(8, IX);
    b_end();
    cname = "ytie-bias8";
    for (i = 0; i < 3; i++)
        proof2b(W[i], cname);
    /* a NaN y: no triangle with it continues */
    bb_begin(16, 40, 2);
    v_random(0);
    {
        hvtx v;
        v_get(3, &v);
        v.y = NAN;
        v_put(3, &v);
    }
    gen(SH_STRIP, 6, 16, IX);
    bb_il(6, IX);
    b_end();
    cname = "ytie-nan6";
    for (i = 0; i < 3; i++)
        proof2b(W[i], cname);
    /* part A's strip and fan on the same band and fan, with bit 2 (0x1d): part A applies no
     * tie rule - its stream is proven unchanged - so its continued triangles may be set up from
     * another (A, B, C): counted (asort), the measure of part A's own exposure, not failed */
    bb_begin(20, 40, 2);
    v_random(0);
    v_band(0, 8, 40.0f, 72.0f);
    v_tfan(10);
    prim(19, 0, 8);
    prim(21, 10, 6);
    b_end();
    cname = "ytie-parta";
    proof2b(0x1d, cname);
    /* random: every shape with its vertices on two to four rows (some on a band), IL and IL2,
     * every cull mode, stages 0-2, the payload and period varied */
    for (k = 0; k < (quick ? 60u : 400u); k++) {
        hu32 V = 8 + rnd() % 40, rows = 2 + rnd() % 3, n = 1 + rnd() % 30, s = 0;
        int kind = (int)(rnd() % SH_NSHAPES);
        il2 = rnd() & 1;
        if (il2)
            s = rnd() % 4;
        bb_begin(V + s, rnd() % 4 == 0 ? 44 : 40, rnd() % 3);
        v_random(0);
        if (k % 5 == 4) {
            v_band(s, V - 2, 24.0f, 64.0f);
        } else {
            for (i = 0; i < V + s; i++) {
                hvtx v;
                v_get(i, &v);
                v.y = 24.0f + 40.0f * (float)(rnd() % rows);
                v_put(i, &v);
            }
        }
        bb_rs(22, rnd() % 4);
        gen(kind, n, V, IX);
        if (il2)
            bb_il2(s, n, IX);
        else
            bb_il(n, IX);
        b_end();
        K.period = k % 3 == 0 ? 0 : k % 3 == 1 ? 3 : 7;
        K.prof_on = (k >> 1) & 1;
        snprintf(nm, sizeof nm, "ytie-random-%u", k);
        cname = nm;
        proof2b(0x19, NULL);
        proof2b(P2W[k % NP2], NULL);
    }
    K.prof_on = 0;
    rng = rng0;
}

/* ---- proof 3: a stall the FIFO guard RECOVERS (part A's proof 3, for bit 3). Runs after
 * every other proof: it consumes rnd() and prints no D line ---- */
static snap SR;
static void p3_reference(hu32 word)
{
    hu32 w0 = K.word, s0 = K.stall_at, r0 = K.recover;
    K.word = word & ~FS_BITS;
    K.absent = 0;
    K.stall_at = 0;
    K.recover = 0;
    cword = word;
    MK = &K;
    m_chip = 0;
    run(1, &K, &SR, 3);
    model(&SR, &MR);
    if (SR.r.give_ups || SR.r.recov || MR.resets || MR.bad || MR.ntri > MTRI ||
        MR.ntri != (int)SR.r.tris)
        fail("P3_HARNESS", "the reference: %u give-ups, %u recoveries, %d formed, %u counted",
             SR.r.give_ups, SR.r.recov, MR.ntri, SR.r.tris);
    K.word = w0;
    K.stall_at = s0;
    K.recover = r0;
}
static int subseq(const mrun *a, const mrun *b)
{
    int i, j = 0;
    if (a->ntri > MTRI || b->ntri > MTRI)
        return 0;
    for (i = 0; i < b->ntri; i++) {
        while (j < a->ntri && !same_tri(&a->tri[j], &b->tri[i]))
            j++;
        if (j == a->ntri)
            return 0;
        j++;
    }
    return 1;
}
/* b's triangles matched to a's as subseq() matches them: each in a list part B took set up
 * from its match's (A, B, C) - the y sort (2026-12-24 review) */
static int sort_kept(const mrun *a, const mrun *b)
{
    int i, j = 0;
    if (a->ntri > MTRI || b->ntri > MTRI)
        return 0;
    for (i = 0; i < b->ntri; i++) {
        while (j < a->ntri && !same_tri(&a->tri[j], &b->tri[i]))
            j++;
        if (j == a->ntri)
            return 0;
        if (b_part(b->tri[i].span) && !same_sort(&a->tri[j], &b->tri[i]))
            return 0;
        j++;
    }
    return 1;
}
static void p3_path(const char *path, const snap *s, mrun *m, hu32 word, int bit3)
{
    int lost, sp, i;
    m_chip = 0;                             /* the driver's view */
    model(s, m);
    if (s->r.give_ups || m->resets != (int)s->r.recov)
        fail("P3_HARNESS", "%s: %u give-ups, %d resets traced for %u recoveries", path,
             s->r.give_ups, m->resets, s->r.recov);
    if (m->bad)
        fail("P3_MODEL", "%s: a vertex without x/y, or outside a command: %d", path, m->bad);
    if (m->ntri != (int)s->r.tris)
        fail("P3_COUNT", "%s: %d triangles formed, %u counted", path, m->ntri, s->r.tris);
    if (!subseq(&MR, m))
        fail("P3_TRIS", "%s: %d triangles, not the three-vertex stream's %d in order", path,
             m->ntri, MR.ntri);
    else if (!sort_kept(&MR, m))
        fail("P3_SORT", "%s: a triangle set up from another (A, B, C) than the three-vertex "
             "stream's", path);
    lost = MR.ntri - m->ntri;
    if (lost > (int)s->r.recov)
        fail("P3_LOST", "%s: %d triangle(s) lost to %u recovered stall(s)", path, lost, s->r.recov);
    if (m->stale)
        fail("P3_RESET", "%s: %d vertex command(s) after a reset before the state was sent "
             "again, or a DRAW before its BEGIN", path, m->stale);
    if (m->fan_marks)
        fail("P3_FAN", "%s: sSetupMode's fan bit on at %d boundaries", path, m->fan_marks);
    if ((s->r.d3d_fast || K.prof_on) && m->payload != (int)s->r.payload)
        fail("P3_PAYLOAD", "%s: payload %u counted, %d written", path, s->r.payload, m->payload);
    if (bit3) {
        /* the census counts what was drawn - a START or a CONT as formed - and not the
         * triangle a recovery dropped; 53 counts the lists part B took, so no more */
        long tr = 0, st = 0, co = 0, rf = 0, a_tris = 0, a_verts = 0, a_spans = 0, b_spans = 0;
        for (i = 0; i < m->ntri && i < MTRI; i++) {
            int t_sp = m->tri[i].span;
            if (b_part(t_sp)) {
                tr++;
                st += m->tri[i].start;
                co += !m->tri[i].start;
            } else if (b_span(t_sp) && BS[t_sp].valid) {
                rf++;
            }
            if (a_live(t_sp, word)) {
                a_tris++;
                a_verts += m->tri[i].start ? 3 : 1;
            }
        }
        for (sp = 0; sp < nx && sp < MSPAN; sp++) {
            a_spans += a_live(sp, word);
            if (b_live(sp, word)) {
                b_spans++;
                ST.rec_mid += m->span_mid[sp];
            }
        }
        if ((long)s->r.au[0] != tr || (long)s->r.au[1] != st || (long)s->r.au[2] != co ||
            (long)s->r.au[5] != rf || s->r.blive[1] > s->r.au[0] ||
            s->r.blive[2] > 3u * s->r.au[1] + s->r.au[2] || (long)s->r.blive[0] > b_spans)
            fail("P3_CENSUS", "%s: census %u tris %u/%u starts/conts %u refused, 53 %u lists %u "
                 "tris %u vertices; the lists formed %ld %ld/%ld %ld in %ld", path, s->r.au[0],
                 s->r.au[1], s->r.au[2], s->r.au[5], s->r.blive[0], s->r.blive[1], s->r.blive[2],
                 tr, st, co, rf, b_spans);
        if ((armed_new(word) & FS_STRIP) &&
            ((long)s->r.st[1] != a_tris || (long)s->r.st[2] != a_verts ||
             s->r.live[1] > s->r.st[1] || s->r.live[2] > s->r.st[2] || (long)s->r.live[0] > a_spans))
            fail("P3_CENSUS", "%s: part A census %u tris %u vertices, 51 %u/%u/%u; its "
                 "primitives formed %ld (%ld vertices) in %ld", path, s->r.st[1], s->r.st[2],
                 s->r.live[0], s->r.live[1], s->r.live[2], a_tris, a_verts, a_spans);
    }
    ST.recov[bit3] += s->r.recov;
    ST.lost[bit3] += lost;
    m_chip = 1;                             /* the chip's view */
    model(s, m);
    m_chip = 0;
    if (!subseq(&MR, m))
        fail("P3_CHIP", "%s: the chip set up %d triangles, not the three-vertex stream's %d in "
             "order", path, m->ntri, MR.ntri);
    else if (!sort_kept(&MR, m))
        fail("P3_SORT", "%s, the chip's view: a triangle set up from another (A, B, C)", path);
    if (m->stale)
        fail("P3_RESET", "%s, the chip's view: %d stale vertex command(s)", path, m->stale);
    ST.chip_lost[bit3] += MR.ntri - m->ntri;
    if (s->r.recov == 1 && MR.ntri - m->ntri > ST.chip1[bit3])
        ST.chip1[bit3] = MR.ntri - m->ntri;
}
static void proof3(hu32 word, hu32 recover, hu32 restall)
{
    hu32 w0 = K.word;
    K.absent = 0;
    K.recover = recover;
    K.restall = restall;
    cword = word;
    MK = &K;
    K.word = word;
    run(1, &K, &SB, 1);                     /* bit 3 */
    K.word = word & ~FS_BITS;
    run(1, &K, &SC, 2);                     /* the three-vertex stream, this tree */
    if (have_pa && recover == 1) {          /* bit 3 clear: the recovery is part A's tree's */
        u64 h, hr;
        int n;
        hu32 t, rc;
        K.word = word & ~FS_AUTOSTRIP;
        run(1, &K, &SP, 0);
        h = h_trace(&SP);
        hr = h_res2(&SP.r);
        n = SP.n;
        t = SP.r.tris;
        rc = SP.r.recov;
        run(2, &K, &SP, 0);
        if (h_trace(&SP) != h || SP.n != n || h_res2(&SP.r) != hr || SP.r.tris != t || SP.r.recov != rc)
            fail("P3_PA", "with bit 3 clear the run is not part A's tree's");
        ST.p3_pa++;
    }
    K.word = word;
    ST.p3++;
    p3_path("bit 3", &SB, &MB, word, 1);
    p3_path("three-vertex", &SC, &MA, word, 0);
    K.word = w0;
    K.recover = K.restall = 0;
}
/* at every `step`th write of the stream in K for bit 3 alone and with bit 2, every third of
 * those for the other words: once, and three times (the next stall 1 or 23 writes after each
 * reset) */
static void p3_every_write(const char *name, hu32 step)
{
    static const hu32 W3[] = { 0x19, 0x1d, 0x1b, 0x08, 0x5a, 0x119, 0x11f };
    hu32 at, total, wi;
    int i;
    char nm[80];
    for (wi = 0; wi < sizeof W3 / sizeof W3[0]; wi++) {
        hu32 st = wi < 2 ? step : 3 * step;
        p3_reference(W3[wi]);
        total = 0;
        for (i = 0; i < SR.n && i < TRMAX; i++)
            total += SR.t[i].k == T_W;
        for (at = 1; at <= total + 1; at += st) {
            K.stall_at = at;
            snprintf(nm, sizeof nm, "%s-at%u", name, at);
            cname = nm;
            proof3(W3[wi], 1, 0);
            proof3(W3[wi], 3, at & 1 ? 1 : 23);
        }
        K.stall_at = 0;
    }
}
static void t_recover(void)
{
    int k;
    char nm[64];
    /* lists of each kind, a part A fan, a list, and the fan-strip list in a second call */
    bb_begin(16, 40, 2);
    v_random(0);
    gen(SH_FAN, 4, 8, IX);
    bb_il(4, IX);
    gen(SH_STRIP, 4, 8, IX);
    bb_il2(2, 4, IX);
    prim(21, 0, 3);
    b_list(2, 2);
    b_call();
    bb_il2(1, 8, FS8);
    b_end();
    K.period = 3;
    p3_every_write("recover", quick ? 5 : 1);
    /* long ones: a stall in the middle of a list has a long rest */
    bb_begin(48, 44, 1);
    v_random(0);
    bb_rs(22, 2);
    gen(SH_STRIP, 16, 40, IX);
    bb_il(16, IX);
    gen(SH_FAN, 12, 40, IX);
    bb_il2(4, 12, IX);
    gen(SH_WALK, 16, 40, IX);
    bb_il(16, IX);
    prim(19, 0, 6);
    bb_il(8, FS8);
    b_end();
    K.period = 7;
    p3_every_write("recover-long", quick ? 23 : 5);
    for (k = 0; k < (quick ? 24 : 200); k++) {
        hu32 j, ncmd = 2 + rnd() % 8, total;
        int i;
        bb_begin(12 + rnd() % 40, rnd() % 4 == 0 ? 44 : 40, rnd() % 3);
        v_random(1);
        for (j = 0; j < ncmd; j++) {
            hu32 r = rnd() % 10, n = 1 + rnd() % 20, b0 = rnd() % 6;
            if (rnd() % 4 == 0)
                bb_rs(22, rnd() % 4);
            if (r < 4) {
                gen((int)(rnd() % SH_NSHAPES), n, K.nverts, IX);
                bb_il(n, IX);
            } else if (r < 7) {
                gen((int)(rnd() % SH_NSHAPES), n, K.nverts > b0 ? K.nverts - b0 : 3, IX);
                bb_il2(b0, n, IX);
            } else if (r < 8) {
                b_list(0, n % 4);
            } else {
                prim(r == 8 ? 19 : 21, 0, n % 9 < K.nverts - 2 ? n % 9 : 1);
            }
        }
        if (rnd() % 3 == 0) {
            b_call();
            gen(SH_FAN, 1 + rnd() % 6, K.nverts, IX);
            bb_il(1 + rnd() % 6, IX);
        }
        b_end();
        K.period = (hu32)(k % 3 == 0 ? 3 : k % 3 == 1 ? 7 : 1);
        K.prof_on = (hu32)(k & 1);
        {
            static const hu32 W[] = { 0x19, 0x1b, 0x08, 0x5a, 0x119, 0x1d, 0x11f, 0xffffffffu };
            hu32 word = W[rnd() % 8], rec = 1 + rnd() % 3, re = rnd() % 40;
            p3_reference(word);
            total = 0;
            for (i = 0; i < SR.n && i < TRMAX; i++)
                total += SR.t[i].k == T_W;
            K.stall_at = 1 + rnd() % (total + 1);
            snprintf(nm, sizeof nm, "recover-random-%d", k);
            cname = nm;
            proof3(word, rec, re);
            K.stall_at = 0;
        }
    }
    K.prof_on = 0;
    /* ties (2026-12-24 review), last: a quad grid on rows of one y, a band (IL2) and the tied
     * fan (IL2) - a stall anywhere, and the (A, B, C) of what is drawn still the three-vertex
     * stream's (P3_SORT) */
    bb_begin(30, 40, 2);
    v_random(0);
    v_grid(0, 2, 24.0f, 16.0f);
    v_band(12, 8, 40.0f, 72.0f);
    v_tfan(22);
    gen(SH_GRID, 12, 12, IX);
    bb_il(12, IX);
    gen(SH_STRIP, 8, 10, IX);
    bb_il2(12, 8, IX);
    gen(SH_FAN, 6, 8, IX);
    bb_il2(22, 6, IX);
    b_end();
    K.period = 3;
    p3_every_write("recover-ytie", quick ? 5 : 1);
}

int main(int argc, char **argv)
{
    quick = argc > 1 && !strcmp(argv[1], "quick");
#ifdef HAVE_BASE
    have_base = 1;
#endif
#ifdef HAVE_PA
    have_pa = 1;
#endif
    printf("BASE %d PA %d\n", have_base, have_pa);
    t_counts();
    t_shapes();
    t_guard();
    t_refused();
    t_sequences();
    t_stalls();
    t_random(quick ? 120 : 700);
    t_ties();                           /* proof 2 only, the rng put back */
    t_recover();                        /* last: see proof 3 */
    printf("STATSB p1=%ld p1_pa=%ld p1_base=%ld p2=%ld p2_pa=%ld blive=%ld alive=%ld both=%ld "
           "bcont=%ld bfan_cont=%ld bswitch=%ld bcull_drawn=%ld bculled=%ld bcull_starts=%ld "
           "brestart=%ld btrips=%ld bgave=%ld bgave_live=%ld brefused=%ld bskipped=%ld "
           "brepeat=%ld btie=%ld btie_cont=%ld asort=%ld\n", ST.p1, ST.p1_pa, ST.p1_base, ST.p2,
           ST.p2_pa, ST.blive, ST.alive, ST.both, ST.bcont, ST.bfan_cont, ST.bswitch,
           ST.bcull_drawn, ST.bculled, ST.bcull_starts, ST.brestart, ST.btrips, ST.bgave,
           ST.bgave_live, ST.brefused, ST.bskipped, ST.brepeat, ST.btie, ST.btie_cont, ST.asort);
    printf("STATSB3 p3=%ld p3_pa=%ld recov_b=%ld recov_c=%ld lost_b=%ld lost_c=%ld rec_mid=%ld "
           "chip_lost_b=%ld chip_lost_c=%ld chip1_b=%ld chip1_c=%ld\n", ST.p3, ST.p3_pa, ST.recov[1],
           ST.recov[0], ST.lost[1], ST.lost[0], ST.rec_mid, ST.chip_lost[1], ST.chip_lost[0],
           ST.chip1[1], ST.chip1[0]);
    printf("%s: %d failure(s)\n", fails ? "FAILED" : "PASSED", fails);
    return fails != 0;
}
'''


def _model_source():
    pre = A.MODEL_C[:A.MODEL_C.index("/* ---- the words ---- */")]
    assert pre.count(_RUN_A) == 1, "part A's run() is not the one this harness extends"
    return pre.replace(_RUN_A, _RUN_B) + MODEL_B


def _cc():
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - G49 part B's proofs were NOT run")
    return cc


def _fixed(tmp):
    """the parts every build shares: the model, the base tree's side and part A's tree's,
    each when this clone has it"""
    _cc()
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "h.h").write_text(COMMON_H)
    objs, flags = [], []
    b = _git_tree(BASE, tmp / "base")
    if b is not None:
        objs.append(A._compile(tmp, "drv_base", A._side(b[0], False), b[1], ["-DRUN_NAME=run_base"]))
        flags.append("-DHAVE_BASE")
    pa = _part_a_commit()
    p = _git_tree(pa, tmp / "pa") if pa else None
    if p is not None:
        objs.append(A._compile(tmp, "drv_pa", A._side(p[0], 1), p[1],
                               ["-DRUN_NAME=run_pa", "-DHAVE_PART_A"]))
        flags.append("-DHAVE_PA")
    objs.insert(0, A._compile(tmp, "model", _model_source(), KMD, flags))
    return objs, b is not None, p is not None


def _with(tmp, fixed, srcs, root, strict=True):
    """the program with this side (this tree, or a mutant of it: a warning allowed)"""
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "h.h").write_text(COMMON_H)
    o = A._compile(tmp, "drv_new", A._side(srcs, True), root,
                   ["-DRUN_NAME=run_new", "-DHAVE_PART_A", "-DHAVE_PART_B"], strict)
    return A._link(tmp, fixed + [o])


def _stats(out, tag):
    m = re.search(rf"^{tag} (.*)$", out, re.M)
    assert m, out[-2000:]
    return {k: int(v) for k, v in (kv.split("=") for kv in m.group(1).split())}


@pytest.fixture(scope="module")
def fixed(tmp_path_factory):
    return _fixed(tmp_path_factory.mktemp("strip_b_fixed"))


@pytest.fixture(scope="module")
def proof(fixed, tmp_path_factory):
    objs, have_base, have_pa = fixed
    srcs, root = A._new_tree()
    exe = _with(tmp_path_factory.mktemp("strip_b"), objs, srcs, root)
    rc, out = A._run(exe)
    return rc, out, have_base, have_pa


def test_part_b_from_its_true_source_bit_3_clear_is_exact_and_set_forms_the_same_triangles(proof):
    """The three proofs (module docstring) over: every list shape x IL and IL2
    x 0/1/2 stages x every cull mode; a big S/W or T/W at every vertex of a
    strip list, a fan list and a fan-strip IL2, and at the guard's edge (256.0
    exactly is NOT big, nor 255.75 or -256); flat, wireframe, point, out of
    range everywhere, first and last, the command FIFO on, n = 0, no vertices,
    the states put back; lists between part A's primitives over two calls; a
    chip that stops at every write; 700 random streams; twenty words with bit
    3 clear and the absent value against part A's tree, nineteen with bit 3
    set against the model and the oracle; and proof 3, a stall the FIFO guard
    recovers, once or three times, at every write of one stream, every third
    of a longer one, and in 200 random streams."""
    rc, out, have_base, have_pa = proof
    tail = "\n".join(out.splitlines()[-40:])
    assert "FAIL " not in out and rc == 0 and "PASSED: 0 failure(s)" in out, tail
    assert f"BASE {int(have_base)} PA {int(have_pa)}" in out


def test_bit_3_clear_is_part_a_against_its_tree_or_its_frozen_digest(proof):
    """Proof 1's record. With part A's commit in the clone the program compared
    every run with part A's tree's, entry by entry, and that tree's digest is
    the frozen one; without it, this tree's digest must be the frozen one."""
    rc, out, have_base, have_pa = proof
    if platform.machine().lower() in ("i386", "i486", "i586", "i686", "x86"):
        pytest.skip("a 32-bit x86 host may compute the vertex floats in x87 precision - the digest "
                    "was NOT compared (the part A tree comparison above still ran)")
    here, n = A._digest(out, "D")
    assert n == FROZEN_B_LINES, n
    if have_pa:
        pa, npa = A._digest(out, "E")
        assert npa == n and pa == here
        assert pa == FROZEN_B, pa
    else:
        assert here == FROZEN_B, ("part A's commit (" + PART_A_GREP + ") is not in this clone and "
                                  "this tree's bit-3-clear digest is not part A's tree's: " + here)


def test_the_proof_exercised_what_it_claims(proof):
    """STATSB: lists part B took, continued triangles (strip and fan steps,
    mode switches inside a list, culled and drawn under culling), culling
    restarts, the guard's restarts and trips, repeats and skipped triangles,
    engines given up with part B live, lists refused, both parts in one run,
    the y-tie rule's STARTs and the continued triangles with a tied pair it
    let through, part A's tied triangles set up from another (A, B, C) (its
    own exposure: counted, and the proof that the sort model sees one) - and
    every proof-1 run compared with part A's tree. STATSB3: stalls recovered
    on each path, and lists drawn on after a recovery in their middle."""
    rc, out, have_base, have_pa = proof
    st = _stats(out, "STATSB")
    for k, floor in FLOORS.items():
        assert st[k] >= floor, (k, st[k], floor)
    assert st["p1"] == FROZEN_B_LINES
    assert st["p1_pa"] == (st["p1"] if have_pa else 0)
    assert (st["p1_base"] > 0) == have_base
    s3 = _stats(out, "STATSB3")
    for k, floor in FLOORS3.items():
        assert s3[k] >= floor, (k, s3[k], floor)
    assert (s3["p3_pa"] > 0) == have_pa and s3["p3_pa"] <= s3["p3"]


def test_a_recovered_stall_costs_one_triangle_and_what_the_chip_lost_is_measured(proof):
    """Proof 3's totals: today's loop loses exactly the stalled triangle to
    each recovery, part B at most that; what the CHIP lost to one recovery -
    the dropped triangle and what the 31-entry PCI FIFO still held - is the
    documented residual, measured here (evidence/g49b_1224/README.md)."""
    rc, out, _, _ = proof
    s3 = _stats(out, "STATSB3")
    assert s3["lost_c"] == s3["recov_c"], s3
    assert s3["lost_b"] <= s3["recov_b"], s3
    assert all(s3[k] <= v for k, v in CHIP1.items()), (s3, CHIP1)
    assert s3["chip1_b"] >= s3["chip1_c"] >= 1, s3


def test_the_short_run_the_mutants_use_is_pinned_too(fixed, tmp_path):
    """The mutation tests run the program with 'quick': unmutated that run
    passes too and its bit-3-clear digest is FROZEN_B_QUICK - part A's
    tree's, when this clone has its commit."""
    objs, have_base, have_pa = fixed
    srcs, root = A._new_tree()
    rc, out = A._run(_with(tmp_path, objs, srcs, root), "quick")
    assert rc == 0 and "PASSED: 0 failure(s)" in out, out[-3000:]
    if platform.machine().lower() in ("i386", "i486", "i586", "i686", "x86"):
        pytest.skip("32-bit x86 host: the digest was NOT compared")
    here, _ = A._digest(out, "D")
    if have_pa:
        assert A._digest(out, "E")[0] == here
    assert here == FROZEN_B_QUICK, here


def test_autostrip_sends_fewer_vertices_and_starts_where_it_must(proof):
    """The numbers (0x19: the default with bit 3; 0x119 the guard off, test
    only; 0x1d with bit 2 too): vertex commands of the three-vertex stream and
    of bit 3, sSetupMode writes, and START (S) or CONT (C) per triangle.
      - a 6-triangle list in strip order, rotated, or as IL2: 8 commands, not
        18, and no mode write; as a fan 8, writing the mode twice (the fan
        bit, then put back);
      - wound the other way: the second triangle is a fan step (the chip keeps
        (a, c)) and the rest strip steps - 8 commands, two mode writes;
      - wound against itself (k k+1 k+2): under culling every triangle is a
        START (18), with culling off it continues (8);
      - a 3x2 quad grid in rows: two strips, 16 of 36 (the second row mixes
        fan and strip steps: two mode writes);
      - a vertex past the S/W guard: STARTs from its first triangle (16; with
        the guard off 8); at a fan's centre, nothing continues (15 of 15);
      - a repeated index starts again and closes the strip (16 of 24); an
        index out of range breaks it (10 of 18); a flat list is today's 18;
      - a fan turning into a strip and back: 10 of 24, four mode writes;
      - a strip split over two commands starts again at the second, whose
        first triangle is a strip's odd one, so the next is a fan step: 10 of
        18, two mode writes;
      - bits 2 and 3: a part A fan, a fan list and a part A strip all
        continue (18 of 36); bit 3 alone only the list (30).
    The y-tie rule (2026-12-24 review; the setup unit sorts by sVy, a tie
    the higher slot first, so a continuation may keep a tied pair in the
    other slot order than the START that drew the triangle before):
      - the 3x2 grid on rows of one y: in row 0 every strip step STARTs (it
        writes the new vertex into a lower slot than the kept vertex on its
        row) and the fan steps continue; row 1 STARTs every triangle - 32 of
        36, not 16;
      - a band strip (even vertices on one row, odd on another): every odd
        triangle STARTs, every even one after the first continues as a fan
        step - 18 of 24, with culling on or off; the same where the odd row's
        y's differ but the 0.5 bias makes them one (2^23 + 1 and 2^23 + 2);
      - a fan: its pivot stays in slot 0, so a tie with the pivot never
        matters; a rim pair on one y continues where the fan steps keep it
        in slot order (3, 4) and STARTs where not (4, 5) - 10 of 18;
      - a NaN y: the three triangles with it START - 14 of 18;
      - part A's strip and fan on the same band and fan continue everything
        (18 of 42): part A applies no rule (counted in STATSB asort)."""
    rc, out, _, _ = proof
    got = A._counts(out)
    want = {
        ("il-strip6", "19"): (18, 8, 0, "SCCCCC"), ("il-strip6", "1d"): (18, 8, 0, "SCCCCC"),
        ("il2-strip6", "19"): (18, 8, 0, "SCCCCC"), ("il-rot6", "19"): (18, 8, 0, "SCCCCC"),
        ("il-fan6", "19"): (18, 8, 2, "SCCCCC"), ("il-rev6", "19"): (18, 8, 2, "SCCCCC"),
        ("il-naive6", "19"): (18, 18, 0, "SSSSSS"), ("il-naive6-nocull", "19"): (18, 8, 0, "SCCCCC"),
        ("il-grid12", "19"): (36, 16, 2, "SCCCCCSCCCCC"),
        ("il-strip6-big4", "19"): (18, 16, 0, "SCSSSS"), ("il-strip6-big4", "119"): (18, 8, 0, "SCCCCC"),
        ("il-fan5-big0", "19"): (15, 15, 0, "SSSSS"), ("il-fan5-big0", "119"): (15, 7, 2, "SCCCC"),
        ("il-fan5-big4", "19"): (15, 13, 2, "SCSSS"),
        ("il-strip6-flat", "19"): (18, 18, 0, "SSSSSS"), ("il-degen8", "19"): (24, 16, 0, "SCCSSCCS"),
        ("il-out7", "19"): (18, 10, 0, "SCCSCC"), ("il-strip1", "19"): (3, 3, 0, "S"),
        ("il-fanstrip8", "19"): (24, 10, 4, "SCCCCCCC"), ("il2-fanstrip8", "19"): (24, 10, 4, "SCCCCCCC"),
        ("il-split3-3", "19"): (18, 10, 2, "SCCSCC"),
        ("mix-a-b", "19"): (36, 30, 2, "SSSSSCCCSSSS"), ("mix-a-b", "1d"): (36, 18, 4, "SCCCSCCCSCCC"),
        # the y-tie rule (2026-12-24 review)
        ("ytie-grid12", "19"): (36, 32, 2, "SSCSCSSSSSSS"),
        ("ytie-grid12-il2", "1d"): (36, 32, 2, "SSCSCSSSSSSS"),
        ("ytie-grid12", "119"): (36, 32, 2, "SSCSCSSSSSSS"),
        ("ytie-band8", "19"): (24, 18, 2, "SSCSCSCS"), ("ytie-band8-nocull", "19"): (24, 18, 2, "SSCSCSCS"),
        ("ytie-bias8", "19"): (24, 18, 2, "SSCSCSCS"),
        ("ytie-fan6", "19"): (18, 10, 2, "SCCSCC"), ("ytie-nan6", "19"): (18, 14, 2, "SSSSCC"),
        ("ytie-parta", "1d"): (42, 18, 2, "SCCCCCCCSCCCCC"),
    }
    for key, (ref, new, modew, pat) in want.items():
        assert key in got, (key, sorted(got))
        g = got[key]
        assert (g[0], g[1], g[2], g[5]) == (ref, new, modew, pat), (key, g)
    # the payload (513 what 35: every vertex word, mode words included) falls with the commands
    assert got[("il-strip6", "19")][3:5] == (88, 198), got[("il-strip6", "19")]
    assert got[("il-fan6", "19")][3:5] == (90, 198), got[("il-fan6", "19")]


def test_only_part_b_changed_since_part_a(tmp_path):
    """Everything part B touched is in the harness: against part A's tree the
    only definitions that differ are part B's (strip_b, strip_b_end,
    strip_b_log, cs_b_count and cs_b_tri, which now counts through it), the
    walk's two list loops, ctx_free (one call), the two structs' fields,
    fast_arm and the switch's bits and event text, and the y-tie rule of the
    2026-12-24 review - VcrDd3dStripY (the sVy word, in the FPU file) and the
    planner's slot tracking and tie check in vcr_3dstrip.h (vcr_strip_seq,
    part A's, untouched); every other function - vcrdd_3d.c's emitters among
    them - is byte for byte part A's."""
    pa = _part_a_commit()
    p = _git_tree(pa, tmp_path) if pa else None
    if p is None:
        pytest.skip("part A's commit (" + PART_A_GREP + ") is not in this clone - the inventory "
                    "was NOT compared")
    pa_srcs, pa_root = p

    def defs(src):
        out = {}
        for m in re.finditer(r"^(?![#\s/*}])([^\n;]*?\b([A-Za-z_]\w*)\s*\([^;{]*?\)\s*)\n?\{",
                             src, re.M):
            out["fn:" + m.group(2)] = src[m.start():src.index("\n}\n", m.start()) + 3]
        for m in re.finditer(r"^typedef struct (\w+) \{.*?^\} \1;\n", src, re.M | re.S):
            out["struct:" + m.group(1)] = m.group(0)
        for m in re.finditer(r"^#define (\w+)(?:.*\\\n)*.*", src, re.M):
            out["def:" + m.group(1)] = m.group(0)
        return out

    want = {
        "display/vcrdd_d3d.c": {"fn:cs_b_count", "fn:cs_b_tri", "fn:strip_b", "fn:strip_b_end",
                                "fn:strip_b_log", "fn:ctx_free", "fn:walk", "struct:cs_prim",
                                "struct:vcr_d3dctx"},
        "display/vcrdd_3d.c": {"fn:VcrDd3dStripY"},
        "display/vcrdd_2d.c": {"fn:fast_arm"},
        "display/vcrdd_3d.h": set(),
    }
    for rel, names in want.items():
        a, b2 = defs(pa_srcs[rel]), defs((KMD / rel).read_text(encoding="latin-1"))
        changed = {k for k in set(a) | set(b2) if a.get(k) != b2.get(k)}
        assert changed == names, (rel, sorted(changed ^ names))
    # the walk: its two list loops start at strip_b() and end with strip_b_end(), nothing else
    wp = A._fn(pa_srcs["display/vcrdd_d3d.c"], "static HRESULT walk(")
    wn = A._fn((KMD / "display/vcrdd_d3d.c").read_text(encoding="latin-1"), "static HRESULT walk(")
    back = wn
    for loop in ("for (i = strip_b(w, &cp, n, p, 8, 0); i < n; i++) {           /* G49 B: bit 3 */",
                 "for (i = strip_b(w, &cp, n, p, 6, s); i < n; i++) {           /* G49 B: bit 3 */"):
        assert back.count(loop) == 1, loop
        back = back.replace(loop, "for (i = 0; i < n; i++) {")
    assert back.count("            strip_b_end(w, &cp);\n") == 2
    assert back.replace("            strip_b_end(w, &cp);\n", "") == wp
    for rel, names in (("include/vcr_ioctl.h", {"def:VCR_FS_AUTOSTRIP", "def:VCR_FS_NOGUARD",
                                                "def:VCR_FS_IMPLEMENTED", "def:VCR_FS_RESERVED"}),
                       ("include/vcr_events.h", {"def:VCR_EVENT_TABLE"}),
                       ("include/vcr_3dstrip.h", {"def:VCR_ST_WHY_TIE", "struct:vcr_strip",
                                                  "fn:vcr_strip_open", "fn:vcr_strip_start_",
                                                  "fn:vcr_strip_cont_", "fn:vcr_strip_tri",
                                                  "fn:vcr_strip_yeq", "fn:vcr_strip_ynan",
                                                  "fn:vcr_strip_slot_", "fn:vcr_strip_ytie_"})):
        a = defs((pa_root / rel).read_text(encoding="latin-1"))
        b2 = defs((KMD / rel).read_text(encoding="latin-1"))
        assert {k for k in set(a) | set(b2) if a.get(k) != b2.get(k)} == names, rel
    for rel in ("include/vcr_3dregs.h", "include/vcr_vtxplan.h", "include/vcr_fifocredit.h",
                "include/vcr_3dseq.h", "include/vcr_cmdfifo.h", "common/vcr_fmt.c", "common/vcr_fog.c"):
        assert (pa_root / rel).read_bytes() == (KMD / rel).read_bytes(), rel


def test_part_a_is_found_by_its_subject_and_is_part_a():
    """The commit the proofs compare against: found by its subject, it has part
    A (strip_a) and not part B (strip_b) - so it is the right tree - and no
    file of this harness names a hash for it."""
    pa = _part_a_commit()
    if pa is None:
        pytest.skip("part A's commit is not in this clone - the frozen digests stand in for it")
    d3d = subprocess.run(["git", "-C", str(REPO), "show", f"{pa}:{KMD_REL}/display/vcrdd_d3d.c"],
                         capture_output=True, text=True, encoding="latin-1").stdout
    assert A._has_fn(d3d, "static ULONG strip_a(") and not A._has_fn(d3d, "static ULONG strip_b(")
    src = Path(__file__).read_text()
    assert pa not in src and pa[:8] not in src


# ---- mutations: each deliberate breakage, and the check that catches it ---------------------

S3 = "include/vcr_3dstrip.h"
D3D = "display/vcrdd_d3d.c"
D2 = "display/vcrdd_2d.c"
MUTANTS = {
    # the planner (vcr_3dstrip.h): the census runs it with every word, so a planner fault
    # moves bit-3-clear counters too - the catch that matters is the chip's triangles
    "continue-on-a-non-shared-edge": (
        S3, "    if (x != s->c && z != s->c) {\n        vcr_strip_start_(s, s->fan, a, b, c, "
            "VCR_ST_WHY_EDGE, o);\n        return;\n    }\n", "", {"P2_TRIS", "P2_PATTERN"}),
    "wrong-parity-after-a-fan-to-strip-switch": (
        S3, "        vcr_strip_cont_(s, 0, n, s->odd ^ 1u, o);",
        "        vcr_strip_cont_(s, 0, n, s->fan ? s->odd : s->odd ^ 1u, o);", {"P2_TRIS", "P2_PATTERN"}),
    "strip-cull-check-with-the-fan-parity": (
        S3, "        if (cull && (x == s->b ? 0u : 1u) != (s->odd ^ 1u)) {",
        "        if (cull && (x == s->b ? 0u : 1u) != (s->fan ? s->odd : s->odd ^ 1u)) {",
        {"P2_TRIS", "P2_PATTERN"}),
    "never-continue": (
        S3, "    if (s->single || s->c == VCR_ST_NONE) {", "    if (1) {", {"P2_PATTERN"}),
    # the y-tie rule (2026-12-24 review): the setup unit sorts a triangle by sVy, a tie the
    # higher slot first - a continuation that leaves a tied pair in the other slot order than
    # a START's is set up from another (A, B, C): P2_SORT sees it, the oracle (BW_TIE) too
    "a-strip-step-ignores-a-tie": (
        S3, "        if (y && vcr_strip_ytie_(s, 0, n, v, y)) {", "        if (0) {",
        {"P2_SORT", "P2_PATTERN"}),
    "a-fan-step-ignores-a-tie": (
        S3, "        if (y && vcr_strip_ytie_(s, 1, n, v, y)) {", "        if (0) {",
        {"P2_SORT", "P2_PATTERN"}),
    "the-new-vertex-tracked-in-the-wrong-slot": (
        S3, "    unsigned p = fan ? s->pb : s->pa;   /* the slot n goes to */",
        "    unsigned p = fan ? s->pa : s->pb;   /* the slot n goes to */", {"P2_SORT", "P2_PATTERN"}),
    "a-tie-checks-the-slots-the-wrong-way": (
        S3, "                vcr_strip_slot_(s, n, p, v[i]) > vcr_strip_slot_(s, n, p, v[j]))",
        "                vcr_strip_slot_(s, n, p, v[i]) < vcr_strip_slot_(s, n, p, v[j]))",
        {"P2_SORT", "P2_PATTERN"}),
    "a-nan-y-continues": (
        S3, "        if (vcr_strip_ynan(y[i]))\n            return 1;\n", "", {"P2_PATTERN"}),
    # strip_b (vcrdd_d3d.c)
    "arm-with-bit-3-clear": (
        D3D, "    if (!(pd->d3d_fast & VCR_FS_AUTOSTRIP))\n        return 0;\n", "", {"P1_TRACE", "P1_LIVE"}),
    "command-fifo-not-refused": (
        D3D, "    if (cp->part != VCR_CS_B || pd->cf.on || pd->cf.armed || !n || !w->stride)",
        "    if (cp->part != VCR_CS_B || !n || !w->stride)", {"P2_PA", "P2_PATTERN", "P2_CENSUS"}),
    "state-refusal-ignored": (
        D3D, "    if (cp->part != VCR_CS_B || pd->cf.on || pd->cf.armed || !n || !w->stride)",
        "    if (pd->cf.on || pd->cf.armed || !n || !w->stride)", {"P2_PATTERN", "P2_PA", "P2_REFUSED"}),
    "culling-ignored": (
        D3D, "            cp->cull = (cp->mode & SM_CULL) != 0;", "            cp->cull = 0;",
        {"P2_TRIS", "P2_PATTERN"}),
    "a-switch-to-strip-sets-the-fan-bit": (
        D3D, "        smode = o.set_mode ? cp->mode | (o.fan ? SM_FAN : 0) : VCR3D_NO_MODE;",
        "        smode = o.set_mode ? cp->mode | SM_FAN : VCR3D_NO_MODE;", {"P2_TRIS", "P2_MODE"}),
    "ignore-the-guard": (
        D3D, "        if (r == VCR3D_ST_BIG && !cp->st.single) {  /* drawn; no continuation from here */\n"
             "            trips++;",
        "        if (0) {  /* drawn; no continuation from here */\n            trips++;", {"P2_GUARD"}),
    "restart-not-handed-on": (
        D3D, "        if (r == VCR3D_ST_RESTART) {\n            /* the S/W guard",
        "        if (0) {\n            /* the S/W guard", {"P2_TRIS", "P2_GUARD"}),
    "restart-forgets-the-chips-fan-bit": (
        D3D, "            cp->st.fan = fan0;\n", "", {"P2_FAN", "P2_MODE", "P2_CENSUS"}),
    "leak-sm-fan": (
        D3D, "        if (!VcrDd3dSetupMode(pd, cp->mode))", "        if (0 && !VcrDd3dSetupMode(pd, cp->mode))",
        {"P2_FAN", "P2_MODE"}),
    "a-lost-mode-switch-forgotten": (
        D3D, "            cp->st.fan |= fan0;\n", "", {"P2_STALL"}),
    "drop-the-rest-after-a-recovered-stall": (
        D3D, "            if (pd->g2d_ok) {", "            if (0) {", {"P3_LOST"}),
    "a-recovered-stall-keeps-continuing": (
        D3D, "                cp->st.single = 1;\n                next = i + 1;\n", "                continue;\n",
        {"P3_RESET", "P3_CHIP", "P3_TRIS"}),
    "a-failed-prepare-leaves-the-planner-open": (
        D3D, "                vcr_strip_break(&cp->st);\n                cp->st.single = 1;\n"
             "                return i + 1;", "                vcr_strip_break(&cp->st);\n"
             "                return i + 1;", {"P3_CENSUS"}),
    "census-counts-the-dropped-triangle": (
        D3D, "            cp->st.fan |= fan0;\n", "            cp->st.fan |= fan0;\n            cs_b_count(cp, &o);\n",
        {"P3_CENSUS"}),
    "census-counts-a-cont-as-two-vertices": (
        D3D, "        cp->conts++;\n    cp->verts += o->kind == VCR_ST_START ? 3 : 1;",
        "        cp->conts++;\n    cp->verts += o->kind == VCR_ST_START ? 3 : 2;",
        {"P2_CENSUS"}),
    "census-counts-nothing": (
        D3D, "        cs_b_count(cp, &o);                     /* the census counts what was sent */\n", "",
        {"P2_CENSUS"}),
    "payload-not-counted": (
        D3D, "    payload(w, before);\n    c->au_live_prims", "    c->au_live_prims", {"P2_PAYLOAD"}),
    "il2-base-ignored": (
        D3D, "strip_b(w, &cp, n, p, 6, s)", "strip_b(w, &cp, n, p, 6, 0)", {"P2_TRIS"}),
    "il-read-with-il2s-record": (
        D3D, "strip_b(w, &cp, n, p, 8, 0)", "strip_b(w, &cp, n, p, 6, 0)", {"P2_TRIS"}),
    "strip_b-gives-the-planner-no-y": (
        D3D, "vcr_strip_tri(&cp->st, id[0], id[1], id[2], cp->cull, yk, &o);",
        "vcr_strip_tri(&cp->st, id[0], id[1], id[2], cp->cull, NULL, &o);", {"P2_SORT", "P2_PATTERN"}),
    "the-y-keys-of-one-vertex": (
        D3D, "            yk[q] = VcrDd3dStripY(&w->d, w->vb + id[q] * w->stride);",
        "            yk[q] = VcrDd3dStripY(&w->d, w->vb + id[0] * w->stride);", {"P2_PATTERN"}),
    "the-y-key-without-the-bias": (
        "display/vcrdd_3d.c", "    x.f = ((const float *)v)[1] + d->xy_bias;",
        "    x.f = ((const float *)v)[1];", {"P2_SORT", "P2_PATTERN"}),
    "53-without-a-list": (
        D3D, "    if (c->au_live_prims)\n        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 53,",
        "    if (1)\n        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 53,", {"P1_LOG"}),
    # the switch (vcrdd_2d.c fast_arm, vcr_ioctl.h)
    "default-includes-bit-3": (
        "include/vcr_ioctl.h", "#define VCR_FS_DEFAULT          (VCR_FS_PACKED | VCR_FS_W1SHARE)",
        "#define VCR_FS_DEFAULT          (VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_AUTOSTRIP)",
        {"P1_DEFAULT", "P1_ARM", "P1_TRACE", "P1_LIVE"}),
    "noguard-only-with-bit-2": (
        D2, "    if (!(fast & (VCR_FS_STRIP | VCR_FS_AUTOSTRIP)))\n        fast &= ~VCR_FS_NOGUARD;",
        "    if (!(fast & VCR_FS_STRIP))\n        fast &= ~VCR_FS_NOGUARD;", {"P2_ARM", "P2_LOG"}),
    "54-without-bit-3": (
        D2, "    if (fast & VCR_FS_AUTOSTRIP)\n        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 54,",
        "    if (1)\n        VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 54,", {"P1_LOG"}),
}


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_breakage_is_caught(name, fixed, tmp_path):
    """Each mutant of the driver (or of a header it includes) fails the proof
    in the category named. A clone without part A's commit sees proof 1's
    mutants through the frozen digest."""
    objs, have_base, have_pa = fixed
    rel, old, new, cats = MUTANTS[name]
    root = tmp_path / "mutant"
    for d in ("include", "common", "display"):
        shutil.copytree(KMD / d, root / d)
    path = root / rel
    text = path.read_text(encoding="latin-1")
    assert text.count(old) == 1, f"{name}: the mutation's anchor is not in {rel} exactly once"
    path.write_text(text.replace(old, new), encoding="latin-1")
    srcs = {r: (root / r).read_text(encoding="latin-1") for r in A.FILES}
    exe = _with(tmp_path / "b", objs, srcs, root, strict=False)
    rc, out = A._run(exe, "quick")
    seen = set(re.findall(r"^FAIL (\w+)", out, re.M))
    if not have_pa and cats <= {"P1_TRACE", "P1_RES", "P1_LOG"}:
        here, _ = A._digest(out, "D")
        assert here != FROZEN_B_QUICK, f"{name}: the bit-3-clear digest did not move"
        return
    assert rc != 0 and seen & cats, f"{name}: caught by {sorted(seen)}, want one of {sorted(cats)}"
