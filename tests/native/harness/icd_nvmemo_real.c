/* icd_nvmemo_real.c - the fork's own NV10 classifier (fxnv10.h + fxnvmatch.h,
 * exported from voidsstr/retro3dfx-gl at a pinned commit) run with the
 * 0.1.111-nv10memo candidate's program memo off and on, over the same streams
 * of combiner calls. Driven by tests/python/test_icd_nvmemo_real.py, which
 * compiles this file once against the candidate's headers and once against
 * the base's (0.1.108-int, 15a6742: no memo at all).
 *
 * Every stream drives ONE struct fxnv_state through fxnv10.h's own setters
 * (each real change bumps the serial, as main/nvcombine.c does) and, after a
 * call, classifies it under a colour mask with one fxnvm_ctx per mode. The
 * answer of each classify - kind, variant, hash - and the context's counters
 * (lookups, misses) go into a per-stream FNV digest; the base build prints
 * the same digest, so "memo off = the base, call for call" is a string compare
 * in the test. With the memo (FXNVM_MEMO defined) the harness also checks,
 * after EVERY classify, that the on context's whole structural cache (fill,
 * next, every entry's key, hash, kind and variant) and its answer equal the
 * off context's, and on every memo answer that the key it would have built
 * IS the key of the entry the memo pointed at (the claim the memo rests on:
 * the key reads no constant and no stage at or above numGeneral).
 *
 * Output, one line per stream:
 *   STREAM <name> steps <n> digest <hex> lookups <n> misses <n>
 *          [memo_hits <n> memo_made <n> memo_stale <n> keyok <n>]
 *   TIME <name> off_ns <x> on_ns <y>          (host timing: reported, not judged)
 * and "DIVERGE ..." + exit 2 on the first difference, "OK" at the end.
 *
 * Pure C: no GL, no Glide, no Win32. The ICD is MIT; nothing here is GPL. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "fxnv10.h"
#include "fxnvmatch.h"

enum {
    VAR_A = 0x8523, VAR_B = 0x8524, VAR_C = 0x8525, VAR_D = 0x8526, VAR_E = 0x8527,
    VAR_F = 0x8528, VAR_G = 0x8529,
    CC0 = 0x852A, CC1 = 0x852B, PRI = 0x852C, SEC = 0x852D, SP0 = 0x852E, SP1 = 0x852F,
    DISC = 0x8530, EF = 0x8531, S0S = 0x8532,
    UI = 0x8536, UINV = 0x8537, EXPN = 0x8538, EXPNEG = 0x8539, HBN = 0x853A, HBNEG = 0x853B,
    SID = 0x853C, SNEG = 0x853D, X2 = 0x853E, X4 = 0x853F, XH = 0x8540, BNH = 0x8541,
    NUMGC = 0x854E, CSC = 0x854F, C0STAGE = 0x8550, C1STAGE = 0x8551,
    ZERO = 0, NONE = 0, FOG = 0x0B60, BLUE = 0x1905, ALPHA = 0x1906, RGB = 0x1907,
    TEX0 = 0x84C0, TEX1 = 0x84C1
};
#define NUNITS 2
#define MASK_A   FXNVM_MASK_A
#define MASK_RGB (FXNVM_MASK_R | FXNVM_MASK_G | FXNVM_MASK_B)
#define N(a) ((int) (sizeof(a) / sizeof((a)[0])))

static struct fxnv_state S;
static struct fxnvm_ctx C_OFF, C_ON;

/* ---- the setters, as the game calls them --------------------------------- */
static void c_ngc(int n) { float v = (float) n; int ch; fxnv_set_param(&S, NUMGC, &v, 0, 1, &ch); }
static void c_csc(int b) { float v = (float) b; int ch; fxnv_set_param(&S, CSC, &v, 0, 1, &ch); }
static void c_const(unsigned w, const float v[4]) { int ch; fxnv_set_param(&S, w, v, 1, 1, &ch); }
static void c_in(unsigned st, unsigned po, unsigned va, unsigned in, unsigned map, unsigned use)
{
    int ch;
    fxnv_set_input(&S, NUNITS, st, po, va, in, map, use, 1, &ch);
}
static void c_out(unsigned st, unsigned po, unsigned ab, unsigned cd, unsigned sum, unsigned sc,
                  unsigned bi, int abd, int cdd, int mux)
{
    int ch;
    fxnv_set_output(&S, NUNITS, st, po, ab, cd, sum, sc, bi, abd, cdd, mux, 1, &ch);
}
static void c_fin(unsigned va, unsigned in, unsigned map, unsigned use)
{
    int ch;
    fxnv_set_final(&S, NUNITS, va, in, map, use, 1, &ch);
}

/* ---- DOOM 3's programs (design section 2; the calls of the retail exe) --- */
static const float AMBV[4] = { 0.5f, 0.115f, 0.8925f, 1.0f };
static void fin_abcd_zero(void)
{
    c_fin(VAR_A, ZERO, UI, RGB); c_fin(VAR_B, ZERO, UI, RGB);
    c_fin(VAR_C, ZERO, UI, RGB); c_fin(VAR_D, ZERO, UI, RGB);
}
static void prog_A(void)
{
    c_ngc(2); c_const(CC0, AMBV);
    c_in(C0STAGE, RGB, VAR_A, CC0, EXPN, RGB); c_in(C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    c_out(C0STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 1, 0, 0);
    c_in(C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE); c_in(C1STAGE, ALPHA, VAR_B, TEX1, UI, ALPHA);
    c_out(C1STAGE, ALPHA, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
    fin_abcd_zero(); c_fin(VAR_G, PRI, UI, ALPHA);
}
static void prog_P1(void)
{
    c_ngc(1); c_out(C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
    fin_abcd_zero(); c_fin(VAR_G, TEX0, UI, ALPHA);
}
static void prog_P2(void)
{
    c_ngc(1);
    c_in(C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB); c_in(C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    c_out(C0STAGE, RGB, SP0, DISC, DISC, NONE, NONE, 1, 0, 0);
    c_fin(VAR_G, SP0, UI, BLUE);
}
static void prog_P4(void)
{
    c_ngc(2);
    c_in(C0STAGE, RGB, VAR_A, TEX1, EXPN, RGB); c_in(C0STAGE, RGB, VAR_B, TEX0, EXPN, RGB);
    c_out(C0STAGE, RGB, PRI, DISC, DISC, X2, BNH, 1, 0, 0);
    c_out(C0STAGE, ALPHA, DISC, DISC, DISC, NONE, NONE, 0, 0, 0);
    c_out(C1STAGE, RGB, PRI, DISC, DISC, NONE, NONE, 0, 0, 0);
    c_in(C1STAGE, ALPHA, VAR_A, PRI, UI, BLUE); c_in(C1STAGE, ALPHA, VAR_B, PRI, UI, BLUE);
    c_out(C1STAGE, ALPHA, PRI, DISC, DISC, X2, BNH, 0, 0, 0);
    c_fin(VAR_D, PRI, UI, RGB); c_fin(VAR_A, ZERO, UI, RGB); c_fin(VAR_B, ZERO, UI, RGB);
    c_fin(VAR_C, ZERO, UI, RGB); c_fin(VAR_G, PRI, UI, ALPHA);
}
static void prog_P3(int v, const float c1[4])   /* P3 and P5 */
{
    c_ngc(1);
    c_in(C0STAGE, RGB, VAR_A, TEX0, UI, RGB);
    if (v == 1) c_in(C0STAGE, RGB, VAR_B, PRI, UI, RGB);
    else if (v == 2) c_in(C0STAGE, RGB, VAR_B, PRI, UINV, RGB);
    else c_in(C0STAGE, RGB, VAR_B, ZERO, UINV, RGB);
    c_in(C0STAGE, RGB, VAR_C, TEX1, UI, RGB); c_in(C0STAGE, RGB, VAR_D, CC1, UI, RGB);
    c_out(C0STAGE, RGB, SP0, SP1, DISC, NONE, NONE, 0, 0, 0);
    c_fin(VAR_A, SP1, UI, RGB); c_fin(VAR_B, SP0, UI, RGB); c_fin(VAR_C, ZERO, UI, RGB);
    c_fin(VAR_D, ZERO, UI, RGB); c_fin(VAR_G, ZERO, UI, ALPHA);
    c_const(CC1, c1);
}

/* ---- a deterministic generator (the same in both builds) ----------------- */
static unsigned rng;
static unsigned rnd(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }
static float rnd01(void) { return (float) (rnd() % 1001u) / 1000.0f; }

/* ---- the check after every call ------------------------------------------ */
static unsigned dig;
static unsigned long steps, keyok;
static const char *sname;

static void fnv(unsigned v)
{
    int b;
    for (b = 0; b < 32; b += 8) { dig ^= (v >> b) & 0xffu; dig *= 16777619u; }
}

static void diverge(const char *what)
{
    printf("DIVERGE stream %s step %lu: %s\n", sname, steps, what);
    exit(2);
}

static void classify(unsigned mask)
{
    int k0 = fxnvm_classify(&C_OFF, &S, mask);
    steps++;
    fnv((unsigned) k0); fnv((unsigned) C_OFF.variant); fnv(C_OFF.hash);
    fnv((unsigned) C_OFF.lookups); fnv((unsigned) C_OFF.misses);
#ifdef FXNVM_MEMO
    {
        unsigned long hits0 = C_ON.memo_hits;
        int k1 = fxnvm_classify(&C_ON, &S, mask), i, j;
        if (k1 != k0 || C_ON.variant != C_OFF.variant || C_ON.hash != C_OFF.hash)
            diverge("the answer (kind, variant or hash)");
        if (C_ON.lookups != C_OFF.lookups || C_ON.misses != C_OFF.misses)
            diverge("lookups or misses");
        if (C_ON.fill != C_OFF.fill || C_ON.next != C_OFF.next)
            diverge("the cache's fill or next");
        for (i = 0; i < C_OFF.fill; i++) {
            const struct fxnvm_entry *a = &C_OFF.e[i], *b = &C_ON.e[i];
            if (a->hash != b->hash || a->kind != b->kind || a->variant != b->variant)
                diverge("a cache entry's hash, kind or variant");
            for (j = 0; j < FXNVM_KEYW; j++)
                if (a->key[j] != b->key[j])
                    diverge("a cache entry's key");
        }
        if (C_OFF.memo_hits || C_OFF.memo_made || C_OFF.memo_stale)
            diverge("the memo worked in the context with memo_on = 0");
        if (C_ON.memo_hits != hits0) {
            /* a memo answer: the key the key path would have built is the
             * key of the entry the memo named */
            unsigned key[FXNVM_KEYW];
            const struct fxnvm_memo *m = &C_ON.m[C_ON.mlast];
            fxnvm_key(&S, mask & 15u, key);
            for (j = 0; j < FXNVM_KEYW; j++)
                if (key[j] != C_ON.e[m->slot].key[j])
                    diverge("a memo answer whose key is not its entry's key");
            keyok++;
        }
    }
#endif
}

static void begin(const char *name, unsigned seed)
{
    sname = name;
    rng = seed;
    dig = 2166136261u;
    steps = keyok = 0;
    fxnv_init(&S);
    S.serial = 0;
    memset(&C_OFF, 0, sizeof(C_OFF));
    memset(&C_ON, 0, sizeof(C_ON));
#ifdef FXNVM_MEMO
    C_ON.memo_on = 1;
#endif
}

static void end(void)
{
    printf("STREAM %s steps %lu digest %08x lookups %lu misses %lu", sname, steps, dig,
           C_OFF.lookups, C_OFF.misses);
#ifdef FXNVM_MEMO
    printf(" memo_hits %lu memo_made %lu memo_stale %lu keyok %lu", C_ON.memo_hits,
           C_ON.memo_made, C_ON.memo_stale, keyok);
#endif
    printf("\n");
}

/* ---- the streams ---------------------------------------------------------- */

/* DOOM 3's interactions: per interaction P1, P2, P3, P4, P5 (an ambient light
 * now and then: A, then P3), each program set call by call and drawn once; the
 * light colour (C1) changes every draw */
static void s_doom3(int ninter)
{
    int n;
    for (n = 0; n < ninter; n++) {
        float c1[4];
        int v = 1 + (int) (rnd() % 3u);
        c1[0] = rnd01(); c1[1] = rnd01(); c1[2] = rnd01(); c1[3] = 1.0f;
        if (rnd() % 16u == 0) {
            prog_A(); classify(MASK_A);
            prog_P3(v, c1); classify(MASK_RGB);
            continue;
        }
        prog_P1(); classify(MASK_A);
        prog_P2(); classify(MASK_A);
        prog_P3(v, c1); classify(MASK_RGB);
        prog_P4(); classify(MASK_A);
        c1[0] = rnd01();
        prog_P3(v, c1); classify(MASK_RGB);
    }
}

/* the same, with constant-only changes between draws (serial moves, program not) */
static void s_constants(int n)
{
    int i;
    prog_P4();
    for (i = 0; i < n; i++) {
        float c[4];
        c[0] = rnd01(); c[1] = rnd01(); c[2] = rnd01(); c[3] = rnd01();
        c_const(rnd() & 1u ? CC0 : CC1, c);
        classify(MASK_A);
        if (rnd() % 8u == 0) {
            prog_P3(1 + (int) (rnd() % 3u), c);
            classify(MASK_RGB);
            prog_P4();
            classify(MASK_A);
        }
    }
}

/* more distinct programs than the structural cache holds (8): its entries
 * are rewritten, so memos go stale and must not answer */
static void s_evict(int n)
{
    static const unsigned regs[] = { TEX0, TEX1, PRI, SEC, CC0, CC1, SP0, FOG, ZERO };
    static const unsigned maps[] = { UI, UINV, EXPN, SID };
    int i;
    for (i = 0; i < n; i++) {
        const unsigned p = rnd() % 13u;   /* 13 programs, 8 cache entries */
        prog_P2();
        c_in(C0STAGE, RGB, VAR_A, regs[p % (unsigned) N(regs)], maps[(p / 3u) % 4u], RGB);
        if (p & 1u)
            c_fin(VAR_G, SP0, UI, p & 2u ? ALPHA : BLUE);
        classify(MASK_A);
        if (rnd() % 4u == 0)
            classify(MASK_RGB | MASK_A);
    }
}

/* random setter calls - any input, output, final input, NUM_GENERAL, clamp,
 * constants - with a classify under a random mask after most of them; dead
 * stage 1 (numGeneral 1) is written too */
static void s_random(int n)
{
    static const unsigned inregs[] = { ZERO, CC0, CC1, FOG, PRI, SEC, SP0, SP1, TEX0, TEX1 };
    static const unsigned finregs[] = { ZERO, CC0, CC1, FOG, PRI, SEC, SP0, SP1, TEX0, TEX1, EF,
                                        S0S };
    static const unsigned maps[] = { UI, UINV, EXPN, EXPNEG, HBN, HBNEG, SID, SNEG };
    static const unsigned uses[] = { RGB, ALPHA, BLUE };
    static const unsigned outregs[] = { DISC, PRI, SEC, SP0, SP1, TEX0, TEX1 };
    static const unsigned scales[] = { NONE, X2, X4, XH };
    static const unsigned biases[] = { NONE, BNH };
    static const unsigned masks[] = { MASK_A, MASK_RGB, MASK_RGB | MASK_A, 0u, FXNVM_MASK_R };
    static const unsigned vars[] = { VAR_A, VAR_B, VAR_C, VAR_D, VAR_E, VAR_F, VAR_G };
    int i;
    for (i = 0; i < n; i++) {
        const unsigned r = rnd() % 100u;
        const unsigned st = C0STAGE + rnd() % 2u, po = rnd() & 1u ? ALPHA : RGB;
        if (r < 40)
            c_in(st, po, VAR_A + rnd() % 4u, inregs[rnd() % (unsigned) N(inregs)],
                 maps[rnd() % (unsigned) N(maps)], uses[rnd() % (unsigned) N(uses)]);
        else if (r < 60)
            c_out(st, po, outregs[rnd() % (unsigned) N(outregs)], outregs[rnd() % (unsigned) N(outregs)],
                  outregs[rnd() % (unsigned) N(outregs)], scales[rnd() % (unsigned) N(scales)],
                  biases[rnd() % (unsigned) N(biases)], (int) (rnd() & 1u), (int) (rnd() & 1u),
                  (int) (rnd() & 1u));
        else if (r < 80)
            c_fin(vars[rnd() % (unsigned) N(vars)], finregs[rnd() % (unsigned) N(finregs)],
                  rnd() & 1u ? UI : UINV, uses[rnd() % (unsigned) N(uses)]);
        else if (r < 88)
            c_ngc(1 + (int) (rnd() % 2u));
        else if (r < 92)
            c_csc((int) (rnd() & 1u));
        else {
            float c[4];
            c[0] = rnd01(); c[1] = rnd01(); c[2] = rnd01(); c[3] = rnd01();
            c_const(rnd() & 1u ? CC0 : CC1, c);
        }
        if (rnd() % 5u)
            classify(masks[rnd() % (unsigned) N(masks)]);
        /* now and then back to a DOOM 3 program, so programs repeat */
        if (rnd() % 23u == 0) {
            switch (rnd() % 4u) {
            case 0: prog_P1(); break;
            case 1: prog_P2(); break;
            case 2: prog_P4(); break;
            default: prog_A(); break;
            }
            classify(MASK_A);
        }
    }
}

static double now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double) t.tv_sec * 1e9 + (double) t.tv_nsec;
}

/* host timing of the DOOM 3 stream's classifies alone (states recorded first) */
static void t_doom3(void)
{
#ifdef FXNVM_MEMO
    enum { NS = 5000 };
    static struct fxnv_state st[NS];
    static unsigned mk[NS];
    int i, n = 0, rep;
    double t0, t1, t2;
    rng = 7u;
    fxnv_init(&S);
    while (n < NS - 8) {
        float c1[4] = { 0.5f, 0.5f, 0.5f, 1.0f };
        c1[0] = rnd01();
        prog_P1(); st[n] = S; mk[n++] = MASK_A;
        prog_P2(); st[n] = S; mk[n++] = MASK_A;
        prog_P3(1, c1); st[n] = S; mk[n++] = MASK_RGB;
        prog_P4(); st[n] = S; mk[n++] = MASK_A;
        c1[1] = rnd01();
        prog_P3(1, c1); st[n] = S; mk[n++] = MASK_RGB;
    }
    memset(&C_OFF, 0, sizeof(C_OFF));
    memset(&C_ON, 0, sizeof(C_ON));
    C_ON.memo_on = 1;
    t0 = now_ns();
    for (rep = 0; rep < 20; rep++)
        for (i = 0; i < n; i++)
            (void) fxnvm_classify(&C_OFF, &st[i], mk[i]);
    t1 = now_ns();
    for (rep = 0; rep < 20; rep++)
        for (i = 0; i < n; i++)
            (void) fxnvm_classify(&C_ON, &st[i], mk[i]);
    t2 = now_ns();
    printf("TIME doom3 off_ns %.1f on_ns %.1f (per classify, %d x 20, host CPU: reported, not "
           "judged)\n", (t1 - t0) / (20.0 * n), (t2 - t1) / (20.0 * n), n);
#endif
}

int main(int argc, char **argv)
{
    (void) argc; (void) argv;
    begin("doom3", 0x2545F491u); s_doom3(20000); end();
    begin("constants", 0x9E3779B9u); s_constants(20000); end();
    begin("evict", 0x85EBCA6Bu); s_evict(40000); end();
    begin("random", 0xC2B2AE35u); s_random(200000); end();
    begin("random2", 0x27D4EB2Fu); s_random(200000); end();
    t_doom3();
    printf("OK\n");
    return 0;
}
