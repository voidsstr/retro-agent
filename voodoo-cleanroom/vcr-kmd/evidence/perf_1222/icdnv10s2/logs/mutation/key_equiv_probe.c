/* key_equiv_probe.c - which one-line key mutants of fxnvmatch.h can change an
 * answer (review of 2026-12-22, finding 1; native_mutants_round2.py beside
 * this file). Reuses tests/native/test_icd_nv10_match.c's helpers (the change
 * table, the random walks, the matcher's arena) with its test list switched
 * off. Build and run from the retro-agent worktree:
 *
 *   gcc -std=c11 -O1 -I tests/native -I tests/native/stubs \
 *       voodoo-cleanroom/vcr-kmd/evidence/perf_1222/icdnv10s2/logs/mutation/key_equiv_probe.c \
 *       -lm -o /tmp/key_equiv_probe && /tmp/key_equiv_probe
 *
 * 1. Scale (K10, K10b, K10c, K10d): every accepted change of a LIVE portion's
 *    scale to each other scale, all else equal - does the kind or variant move?
 *    A key that merges two scales is sound only where that count is 0.
 * 2. The number of general combiners (K25): flipped, accepted - does the kind
 *    move while every key word but key[0]'s number stays equal?
 * 3. An output's register (K31): every accepted change of a portion's three
 *    output registers - does the kind move while the key, with the output
 *    words' register bits cleared, stays equal? And does such a pair read,
 *    on either side, a value the spec leaves undefined (the arena's undef)?
 * Our own code (MIT licence, as the test it includes). */
#include "munit.h"
#undef MUNIT_MAIN
#define MUNIT_MAIN(name, body) static void probe_unused_main_(void) {}
#include "test_icd_nv10_match.c"

static void out_regs_cleared(unsigned key[FXNVM_KEYW])
{
    int st, po, k;
    for (st = 0; st < 2; st++)
        for (po = 0; po < 2; po++)
            for (k = 0; k < 3; k++)
                if (key[KW_OUT(st, po, k)])
                    key[KW_OUT(st, po, k)] &= ~15u;
}

int main(void)
{
    static const unsigned SC[4] = { NONE, X2, X4, XH };
    static const char *const SCN[4] = { "none", "x2", "x4", "x1/2" };
    static const unsigned OR[7] = { DISC, PRI, SEC, SP0, SP1, TEX0, TEX1 };
    long tried[4][4], differ[4][4], ngc = 0, ngc_moved = 0;
    long otried = 0, oequal = 0, omoved = 0, odefined = 0;
    int i, a, b, c, st, po, k;
    probe_unused_main_();
    memset(tried, 0, sizeof(tried));
    memset(differ, 0, sizeof(differ));
    /* 1 and 2 */
    wrng = 0x7F4A7C15u;
    for (i = 0; i < 200000; i++) {
        pair_t p, q;
        unsigned key[FXNVM_KEYW], key2[FXNVM_KEYW], mask, seed = wrng;
        int v0, k0, v1, k1, j, same;
        mask = walk_state(seed, &p);
        if (p.bad)
            continue;
        k0 = kind_of(&p.f, mask, &v0);
        fxnvm_key(&p.f, mask, key);
        for (st = 0; st < 2; st++)
            for (po = 0; po < 2; po++) {
                const struct fxnv_portion *o = &p.f.stage[st][po];
                int live = 0;
                for (k = 0; k < 3; k++)
                    live |= key[KW_OUT(st, po, k)] != 0u;
                if (!live)
                    continue;
                for (a = 0; a < 4 && o->scale != SC[a]; a++)
                    ;
                for (b = 0; b < 4; b++) {
                    if (b == a)
                        continue;
                    q = p;
                    c_out(&q, C0STAGE + st, po ? ALPHA : RGB, o->ab, o->cd, o->sum, SC[b], o->bias,
                          (int) o->abDot, (int) o->cdDot, (int) o->muxSum);
                    if (q.bad)
                        continue;
                    tried[a][b]++;
                    k1 = kind_of(&q.f, mask, &v1);
                    differ[a][b] += k1 != k0 || v1 != v0;
                }
            }
        q = p;
        c_ngc(&q, p.f.numGeneral == 1 ? 2 : 1);
        if (!q.bad) {
            ngc++;
            fxnvm_key(&q.f, mask, key2);
            same = (key[0] & ~0xF0u) == (key2[0] & ~0xF0u);
            for (j = 1; j < FXNVM_KEYW; j++)
                same &= key[j] == key2[j];
            k1 = kind_of(&q.f, mask, &v1);
            ngc_moved += same && (k1 != k0 || v1 != v0);
        }
    }
    printf("1. a live portion's scale changed, all else equal: accepted / kind or variant moved\n");
    printf("   from \\ to %13s %13s %13s %13s\n", SCN[0], SCN[1], SCN[2], SCN[3]);
    for (a = 0; a < 4; a++) {
        printf("   %-9s", SCN[a]);
        for (b = 0; b < 4; b++)
            printf(" %7ld/%-5ld", tried[a][b], differ[a][b]);
        printf("\n");
    }
    printf("2. the number of general combiners flipped: %ld accepted, %ld moved the kind with "
           "every other key word equal\n", ngc, ngc_moved);
    /* 3 */
    wrng = 0x3C6EF372u;
    for (i = 0; i < 100000; i++) {
        pair_t p;
        unsigned key[FXNVM_KEYW], mask, seed = wrng;
        int v0, k0;
        mask = walk_state(seed, &p);
        if (p.bad)
            continue;
        k0 = kind_of(&p.f, mask, &v0);
        fxnvm_key(&p.f, mask, key);
        out_regs_cleared(key);
        for (st = 0; st < 2; st++)
            for (po = 0; po < 2; po++) {
                const struct fxnv_portion *o = &p.f.stage[st][po];
                for (a = 0; a < 7; a++)
                    for (b = 0; b < 7; b++)
                        for (c = 0; c < 7; c++) {
                            pair_t q = p;
                            unsigned key2[FXNVM_KEYW];
                            int v1, k1, u1, u0;
                            if (OR[a] == o->ab && OR[b] == o->cd && OR[c] == o->sum)
                                continue;
                            c_out(&q, C0STAGE + st, po ? ALPHA : RGB, OR[a], OR[b], OR[c], o->scale,
                                  o->bias, (int) o->abDot, (int) o->cdDot, (int) o->muxSum);
                            if (q.bad)
                                continue;
                            otried++;
                            fxnvm_key(&q.f, mask, key2);
                            out_regs_cleared(key2);
                            if (memcmp(key, key2, sizeof(key)))
                                continue;
                            oequal++;
                            k1 = kind_of(&q.f, mask, &v1);
                            if (k1 == k0 && v1 == v0)
                                continue;
                            omoved++;
                            u1 = arena.undef;
                            (void) kind_of(&p.f, mask, &v0);
                            u0 = arena.undef;
                            odefined += !u0 && !u1;
                        }
            }
    }
    printf("3. a portion's output registers changed: %ld accepted, %ld with an equal key once "
           "the output words' register bits are cleared, %ld of those moved the kind - %ld "
           "with no read of an undefined value on either side\n", otried, oequal, omoved, odefined);
    return 0;
}
