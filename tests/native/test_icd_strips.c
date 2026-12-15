/* test_icd_strips.c
 *
 * TRUE-SOURCE test of MY open-source ICD's shared-vertex submission
 * (voodoo-cleanroom MesaFX, fork retro3dfx-gl, ICD 0.1.87, RETROGL_STRIPS):
 * it compiles voodoo-cleanroom/icd-src/fxstrips.h, the byte-identical copy of
 * the fork's src/mesa/drivers/glide/fxstrips.h that fxtris.c includes
 * (tests/python/test_icd_strips_source.py pins the two together).
 *
 * Before 0.1.87 (and with RETROGL_STRIPS unset, still) every triangle of a
 * glDrawElements(GL_TRIANGLES) list reaches Glide on its own: one packet-3
 * header and three full vertices (fx_render_triangles_elts_batched ->
 * grDrawVertexArray(GR_TRIANGLES) -> grDrawTriangle per triangle). With
 * RETROGL_STRIPS=1|2, fxs_build() turns the list into strips / fans /
 * independent triangles. This test asserts, on many index patterns:
 *   - the runs draw EXACTLY the input triangles, in order, with the same
 *     winding (every output triangle equals its input triangle as an ordered
 *     cycle); FXS_DROP ones are absent, FXS_ALONE ones reach Glide as
 *     independent triangles in their own vertex order;
 *   - in RETROGL_STRIPS=2 (FXS_MODE_EXACT) every triangle's setup-unit window
 *     is the triangle exactly, parity 0 (what the unit receives today);
 *   - fxs_classify() makes culling identical: for every triangle it lets
 *     share vertices, a pessimistic model of the setup unit (1/16 snap by
 *     truncation or rounding, 20- or 24-bit arithmetic, area from the window
 *     order, zero-area reject, strip ping-pong) draws or culls it the same in
 *     EVERY vertex window, and the same as today's software+hardware cull;
 *     and a naive "chain whatever shares an edge" rule (the old-buggy
 *     alternative) is shown to change the outcome of real slivers;
 *   - and it counts the vertices saved.
 */
#include "munit.h"
#include <stdlib.h>
#include <string.h>
#include <math.h>

#include "../../voodoo-cleanroom/icd-src/fxstrips.h"

/* ------------------------------------------------------------------ */
/* deterministic PRNG                                                  */
static unsigned int rng_state = 12345u;
static unsigned int rnd(void)
{
    rng_state = rng_state * 1103515245u + 12345u;
    return (rng_state >> 8) & 0xFFFFFFu;
}
static unsigned int rndn(unsigned int n) { return n ? rnd() % n : 0; }
static float rndf(float lo, float hi)
{
    return lo + (hi - lo) * ((float)rnd() / (float)0x1000000);
}

/* ------------------------------------------------------------------ */
/* triangles as ordered cycles                                         */
typedef struct { unsigned int v[3]; } tri_t;

static tri_t mk(unsigned int a, unsigned int b, unsigned int c)
{
    tri_t t; t.v[0] = a; t.v[1] = b; t.v[2] = c; return t;
}
static int lexlt(const unsigned int *a, const unsigned int *b)
{
    if (a[0] != b[0]) return a[0] < b[0];
    if (a[1] != b[1]) return a[1] < b[1];
    return a[2] < b[2];
}
/* the smallest rotation: two triangles are the same oriented triangle iff
 * their normal forms are equal (a reflection is NOT the same) */
static tri_t cyc(tri_t t)
{
    tri_t best = t, r;
    int k;
    for (k = 1; k < 3; k++) {
        r = mk(t.v[k], t.v[(k + 1) % 3], t.v[(k + 2) % 3]);
        if (lexlt(r.v, best.v)) best = r;
    }
    return best;
}
static int same_cyc(tri_t a, tri_t b)
{
    a = cyc(a); b = cyc(b);
    return a.v[0] == b.v[0] && a.v[1] == b.v[1] && a.v[2] == b.v[2];
}
static int same_exact(tri_t a, tri_t b)
{
    return a.v[0] == b.v[0] && a.v[1] == b.v[1] && a.v[2] == b.v[2];
}

/* what a run draws: the GL triangle (winding), the setup unit's window and
 * the strip ping-pong parity - fxstrips.h's header comment */
typedef struct { tri_t gl, win; int pp, kind; } drawn_t;

static unsigned int expand(const unsigned char *kind, const unsigned int *len,
                           unsigned int nruns, const unsigned int *vtx,
                           drawn_t *out)
{
    unsigned int r, off = 0, n = 0, k;
    for (r = 0; r < nruns; r++) {
        const unsigned int L = len[r], *v = vtx + off;
        if (kind[r] == FXS_TRIS) {
            for (k = 0; k + 2 < L; k += 3, n++) {
                out[n].win = out[n].gl = mk(v[k], v[k + 1], v[k + 2]);
                out[n].pp = 0; out[n].kind = FXS_TRIS;
            }
        } else if (kind[r] == FXS_STRIP) {
            for (k = 0; k + 2 < L; k++, n++) {
                out[n].win = mk(v[k], v[k + 1], v[k + 2]);
                out[n].gl = (k & 1) ? mk(v[k + 1], v[k], v[k + 2]) : out[n].win;
                out[n].pp = (int)(k & 1); out[n].kind = FXS_STRIP;
            }
        } else {
            for (k = 1; k + 1 < L; k++, n++) {
                out[n].win = out[n].gl = mk(v[0], v[k], v[k + 1]);
                out[n].pp = 0; out[n].kind = FXS_FAN;
            }
        }
        off += L;
    }
    return n;
}

/* ------------------------------------------------------------------ */
/* build + every structural invariant; returns vertices sent           */
#define CANARY 0xC0DEF00Du

typedef struct {
    unsigned int verts, ntri_drawn, strip_runs, fan_runs, tri_runs, tris;
    unsigned int exact;
} built_t;

static drawn_t g_drawn[20000];

static built_t check_build(const unsigned int *idx, unsigned int ntri,
                           const unsigned char *cls, int mode,
                           unsigned int maxv, const char *what)
{
    built_t b;
    fxs_stats st;
    unsigned char *kind = malloc(ntri + 16), *lnk = malloc(ntri + 16);
    unsigned int *len = malloc((ntri + 16) * sizeof *len);
    unsigned int *nxt = malloc((ntri + 16) * sizeof *nxt);
    unsigned int *vtx = malloc((3 * ntri + 16) * sizeof *vtx);
    unsigned int i, n, e, sumlen = 0, ndrop = 0, k, r;
    int bad = 0;

    memset(&b, 0, sizeof b);
    for (i = 0; i < 16; i++) {
        kind[ntri + i] = 0xAB; len[ntri + i] = CANARY; vtx[3 * ntri + i] = CANARY;
        lnk[ntri + i] = 0xAB; nxt[ntri + i] = CANARY;
    }
    fxs_build(idx, ntri, cls, mode, maxv, lnk, nxt, kind, len, vtx, &st);
    for (i = 0; i < 16; i++)
        if (kind[ntri + i] != 0xAB || len[ntri + i] != CANARY || vtx[3 * ntri + i] != CANARY ||
            lnk[ntri + i] != 0xAB || nxt[ntri + i] != CANARY)
            bad = 1;
    CHECK(!bad, what);   /* wrote past the documented capacity */
    CHECK(st.runs <= ntri, what);

    for (r = 0; r < st.runs; r++) {
        sumlen += len[r];
        if (kind[r] == FXS_TRIS) {
            CHECK(len[r] > 0 && len[r] % 3 == 0, what);
        } else {
            CHECK(kind[r] == FXS_STRIP || kind[r] == FXS_FAN, what);
            CHECK(len[r] >= FXS_MIN_RUN + 2, what);   /* >= 2 triangles */
            CHECK(len[r] <= maxv, what);
            CHECK(!(mode == FXS_MODE_EXACT && kind[r] == FXS_STRIP), what);
        }
        if (r > 0 && kind[r] == FXS_TRIS)
            CHECK(kind[r - 1] != FXS_TRIS, what);   /* triples merge into one run */
    }
    CHECK_EQ_U(sumlen, st.verts);
    CHECK(st.verts <= 3 * ntri, what);

    n = expand(kind, len, st.runs, vtx, g_drawn);
    for (i = 0; i < ntri; i++) ndrop += (cls && cls[i] == FXS_DROP);
    CHECK_EQ_U(n, ntri - ndrop);
    CHECK_EQ_U(st.dropped, ndrop);
    CHECK_EQ_U(st.strip_tris + st.fan_tris + st.tris, n);
    CHECK_EQ_U(st.strip_verts + st.fan_verts + 3 * st.tris, st.verts);

    /* the drawn sequence = the input minus FXS_DROP, in order, same winding */
    e = 0;
    for (i = 0, k = 0; i < ntri && k < n; i++) {
        tri_t in = mk(idx[3 * i], idx[3 * i + 1], idx[3 * i + 2]);
        if (cls && cls[i] == FXS_DROP) continue;
        if (!same_cyc(g_drawn[k].gl, in)) {
            fprintf(stderr, "    %s: triangle %u (%u %u %u) drawn as (%u %u %u)\n", what, i,
                    in.v[0], in.v[1], in.v[2],
                    g_drawn[k].gl.v[0], g_drawn[k].gl.v[1], g_drawn[k].gl.v[2]);
            CHECK(0, "winding or order changed");
        }
        if (g_drawn[k].kind == FXS_TRIS)
            CHECK(same_exact(g_drawn[k].win, in), "an independent triangle lost its vertex order");
        if (cls && cls[i] == FXS_ALONE)
            CHECK(g_drawn[k].kind == FXS_TRIS, "an FXS_ALONE triangle shared vertices");
        if (same_exact(g_drawn[k].win, in) && g_drawn[k].pp == 0) e++;
        if (mode == FXS_MODE_EXACT) {
            CHECK(same_exact(g_drawn[k].win, in), "EXACT: a window is not the triangle as given");
            CHECK(g_drawn[k].pp == 0, "EXACT: parity 1 reached the setup unit");
        }
        k++;
    }
    CHECK_EQ_U(st.exact, e);

    b.verts = st.verts; b.ntri_drawn = n;
    b.strip_runs = st.strip_runs; b.fan_runs = st.fan_runs;
    b.tri_runs = st.tri_runs; b.tris = st.tris; b.exact = st.exact;
    free(kind); free(len); free(vtx); free(lnk); free(nxt);
    return b;
}

/* ------------------------------------------------------------------ */
/* index-list generators                                               */

/* Quake III RB_SurfaceGrid: "vertex order to be reckognized as tristrips" */
static unsigned int gen_q3_grid(unsigned int *idx, unsigned int w, unsigned int h)
{
    unsigned int i, j, n = 0, lw = w + 1;
    for (i = 0; i < h; i++)
        for (j = 0; j < w; j++) {
            unsigned int v1 = i * lw + j + 1, v2 = v1 - 1, v3 = v2 + lw, v4 = v3 + 1;
            idx[n++] = v2; idx[n++] = v3; idx[n++] = v1;
            idx[n++] = v1; idx[n++] = v3; idx[n++] = v4;
        }
    return n / 3;
}

/* q3map SurfaceAsTristrip: zig-zag across a convex n-gon, rotated. q3map
 * stops at nv-2 triangles (for an odd nv its loop's last candidate is
 * degenerate, which it rejects) */
static unsigned int gen_zigzag(unsigned int *idx, unsigned int nv, unsigned int rot)
{
    unsigned int i, n = 0;
    for (i = 0; i < nv - 2 - i; i++) {
        idx[n++] = (nv - 1 - i + rot) % nv;
        idx[n++] = (i + rot) % nv;
        idx[n++] = (nv - 2 - i + rot) % nv;
        if (i + 1 != nv - 1 - i && n / 3 < nv - 2) {
            idx[n++] = (nv - 2 - i + rot) % nv;
            idx[n++] = (i + rot) % nv;
            idx[n++] = (i + 1 + rot) % nv;
        }
    }
    return n / 3;
}

/* q3map SurfaceAsTriFan: centre 0 plus a ring 1..nv-1, emitted (0, c, b) */
static unsigned int gen_q3map_trifan(unsigned int *idx, unsigned int nv)
{
    unsigned int i, n = 0;
    for (i = 1; i < nv; i++) {
        unsigned int c = i + 1 == nv ? 1 : i + 1;
        idx[n++] = 0; idx[n++] = c; idx[n++] = i;
    }
    return n / 3;
}

static void rotate_tri(unsigned int *t, unsigned int r)
{
    unsigned int a = t[0], b = t[1], c = t[2];
    if (r == 1) { t[0] = b; t[1] = c; t[2] = a; }
    if (r == 2) { t[0] = c; t[1] = a; t[2] = b; }
}

/* a true fan (0; 1..nt+1), each triangle optionally turned */
static unsigned int gen_fan(unsigned int *idx, unsigned int nt, int turn)
{
    unsigned int i, n = 0;
    for (i = 1; i <= nt; i++) {
        idx[n] = 0; idx[n + 1] = i; idx[n + 2] = i + 1;
        if (turn) rotate_tri(idx + n, rndn(3));
        n += 3;
    }
    return nt;
}

/* a GL strip over 0..nt+1 (odd triangles reflected), optionally turned,
 * starting from the first or the second parity */
static unsigned int gen_strip(unsigned int *idx, unsigned int nt, int turn, int parity)
{
    unsigned int k, n = 0;
    for (k = 0; k < nt; k++) {
        unsigned int kk = k + (unsigned int)parity;
        if (kk & 1) { idx[n] = k + 1; idx[n + 1] = k; idx[n + 2] = k + 2; }
        else        { idx[n] = k; idx[n + 1] = k + 1; idx[n + 2] = k + 2; }
        if (turn) rotate_tri(idx + n, rndn(3));
        n += 3;
    }
    return nt;
}

static unsigned int gen_soup(unsigned int *idx, unsigned int nt, unsigned int pool)
{
    unsigned int i;
    for (i = 0; i < 3 * nt; i++) idx[i] = rndn(pool);
    return nt;
}

/* ------------------------------------------------------------------ */
/* RETROGL_STRIPS parsing                                              */
TEST(mode_parse_is_strict_and_default_off) {
    CHECK_EQ_I(fxs_mode_from_env(NULL), FXS_MODE_OFF);     /* unset = today */
    CHECK_EQ_I(fxs_mode_from_env(""), FXS_MODE_OFF);
    CHECK_EQ_I(fxs_mode_from_env("0"), FXS_MODE_OFF);
    CHECK_EQ_I(fxs_mode_from_env("1"), FXS_MODE_GL);
    CHECK_EQ_I(fxs_mode_from_env("2"), FXS_MODE_EXACT);
    CHECK_EQ_I(fxs_mode_from_env("3"), FXS_MODE_OFF);
    CHECK_EQ_I(fxs_mode_from_env("11"), FXS_MODE_OFF);
    CHECK_EQ_I(fxs_mode_from_env("1 "), FXS_MODE_OFF);
    CHECK_EQ_I(fxs_mode_from_env(" 1"), FXS_MODE_OFF);
    CHECK_EQ_I(fxs_mode_from_env("yes"), FXS_MODE_OFF);
    CHECK_EQ_I(fxs_mode_from_env("-1"), FXS_MODE_OFF);
}

TEST(kinds_and_cull_values_are_the_literals_glide_h_uses) {
    /* These are literals, not glide.h: the host test has no Glide header.
     * glide.h says GR_TRIANGLE_STRIP 4, GR_TRIANGLE_FAN 5, GR_TRIANGLES 6,
     * GR_CULL_DISABLE 0, GR_CULL_NEGATIVE 1, GR_CULL_POSITIVE 2. The REAL
     * check is fxstrips.c's compile-time fxs_glide_abi_check against the
     * header the ICD is built with - which test_icd_strips_source.py's glue
     * build compiles, and whose values it also reads from that glide.h. */
    CHECK_EQ_I(FXS_STRIP, 4); CHECK_EQ_I(FXS_FAN, 5); CHECK_EQ_I(FXS_TRIS, 6);
    CHECK_EQ_I(FXS_CULL_NONE, 0); CHECK_EQ_I(FXS_CULL_NEG, 1); CHECK_EQ_I(FXS_CULL_POS, 2);
}

/* ------------------------------------------------------------------ */
/* the old behaviour, and what the runs do on Quake III's own patterns  */
static unsigned int idxbuf[3 * 20000];

TEST(old_cost_three_vertices_a_triangle_builder_with_sharing_off) {
    /* The OLD COST, as a reference for the savings below: with sharing off
     * the builder degenerates to one GR_TRIANGLES run, 3 vertices a triangle,
     * every window the triangle as given - what fx_render_triangles_elts_
     * batched sends. This is NOT a test of the off renderer: with
     * RETROGL_STRIPS unset the ICD never calls fxs_build at all. That
     * guarantee is test_icd_strips_source.py's (the 0.1.86 renderer text and
     * its single install site) plus the masked machine-code diff of the
     * built DLL against 0.1.86 (voodoo-cleanroom/tools/pe_codediff.py). */
    unsigned int nt = gen_q3_grid(idxbuf, 6, 4);
    built_t b = check_build(idxbuf, nt, NULL, FXS_MODE_OFF, 3 * nt, "off/grid");
    CHECK_EQ_U(b.verts, 3 * nt);
    CHECK_EQ_U(b.tri_runs, 1);
    CHECK_EQ_U(b.strip_runs + b.fan_runs, 0);
    CHECK_EQ_U(b.exact, nt);
}

TEST(q3_grid_rows_become_one_strip_each) {
    unsigned int w, h;
    for (h = 1; h <= 6; h++)
        for (w = 1; w <= 9; w++) {
            unsigned int nt = gen_q3_grid(idxbuf, w, h);
            built_t g = check_build(idxbuf, nt, NULL, FXS_MODE_GL, 3 * nt, "GL/grid");
            built_t x = check_build(idxbuf, nt, NULL, FXS_MODE_EXACT, 3 * nt, "EXACT/grid");
            /* GL: a row of w quads is one strip of 2w+2 vertices (a patch
             * one quad wide does better: it chains down the column) */
            if (w >= 2) {
                CHECK_EQ_U(g.strip_runs, h);
                CHECK_EQ_U(g.tris, 0);
                CHECK_EQ_U(g.verts, h * (2 * w + 2));
            } else {
                CHECK(g.verts <= h * (2 * w + 2), "a one-quad-wide patch got worse than a strip a row");
            }
            /* EXACT: (B_j, A_j+1) pairs are fans with exact windows; the
             * first and last triangle of each row stay independent */
            CHECK_EQ_U(x.fan_runs, h * (w - 1));
            CHECK_EQ_U(x.tris, 2 * h);
            CHECK_EQ_U(x.verts, h * (4 * (w - 1) + 6));
        }
}

TEST(q3map_zigzag_polygons) {
    unsigned int nv, rot;
    for (nv = 3; nv <= 16; nv++)
        for (rot = 0; rot < nv; rot++) {
            unsigned int nt = gen_zigzag(idxbuf, nv, rot);
            built_t g = check_build(idxbuf, nt, NULL, FXS_MODE_GL, 3 * nt, "GL/zigzag");
            check_build(idxbuf, nt, NULL, FXS_MODE_EXACT, 3 * nt, "EXACT/zigzag");
            CHECK_EQ_U(nt, nv - 2);
            if (nv >= 4) {   /* the whole polygon is one strip of nv vertices */
                CHECK_EQ_U(g.strip_runs + g.fan_runs, 1);
                CHECK_EQ_U(g.verts, nv);
            } else {
                CHECK_EQ_U(g.verts, 3);
            }
        }
}

TEST(q3_quad_is_a_strip_in_gl_mode_and_independent_in_exact) {
    /* q3map's quad: (3,0,2),(2,0,1) */
    unsigned int q[6] = { 3, 0, 2, 2, 0, 1 };
    built_t g = check_build(q, 2, NULL, FXS_MODE_GL, 6, "GL/quad");
    built_t x = check_build(q, 2, NULL, FXS_MODE_EXACT, 6, "EXACT/quad");
    CHECK_EQ_U(g.verts, 4);
    CHECK_EQ_U(x.verts, 6);   /* neither window can be exact */
}

TEST(q3map_trifans_pair_up) {
    unsigned int nv;
    for (nv = 4; nv <= 14; nv++) {
        unsigned int nt = gen_q3map_trifan(idxbuf, nv);
        built_t g = check_build(idxbuf, nt, NULL, FXS_MODE_GL, 3 * nt, "GL/trifan");
        check_build(idxbuf, nt, NULL, FXS_MODE_EXACT, 3 * nt, "EXACT/trifan");
        /* reverse-wound ring: consecutive triangles chain only two at a time */
        CHECK(g.verts < 3 * nt || nt < 2, "q3map trifan saved nothing");
    }
}

/* the vertices the best order-preserving runs need for a GL strip of nt
 * triangles that starts at parity 0 or 1. Out of phase (parity 1) the first
 * triangle cannot open a fresh strip - its reflection would - so it goes
 * alone and the rest is one strip: nt + 4. */
static unsigned int strip_cost(unsigned int nt, unsigned int parity)
{
    if (nt == 1) return 3;
    if (parity == 0 || nt == 2) return nt + 2;
    return nt + 4;
}

TEST(true_fans_and_strips_any_rotation_any_parity) {
    unsigned int nt, rep, parity;
    for (nt = 1; nt <= 40; nt++) {
        unsigned int n = gen_fan(idxbuf, nt, 0);
        built_t x = check_build(idxbuf, n, NULL, FXS_MODE_EXACT, 3 * n, "EXACT/fan");
        built_t g = check_build(idxbuf, n, NULL, FXS_MODE_GL, 3 * n, "GL/fan");
        if (nt >= 2) {   /* an exactly-ordered fan is one fan in both modes */
            CHECK_EQ_U(x.verts, nt + 2);
            CHECK_EQ_U(g.verts, nt + 2);
        }
        for (parity = 0; parity < 2; parity++) {
            n = gen_strip(idxbuf, nt, 0, (int)parity);
            g = check_build(idxbuf, n, NULL, FXS_MODE_GL, 3 * n, "GL/strip");
            check_build(idxbuf, n, NULL, FXS_MODE_EXACT, 3 * n, "EXACT/strip");
            CHECK_EQ_U(g.verts, strip_cost(nt, parity));
        }
        for (rep = 0; rep < 8; rep++) {   /* every triangle randomly turned */
            n = gen_fan(idxbuf, nt, 1);
            g = check_build(idxbuf, n, NULL, FXS_MODE_GL, 3 * n, "GL/fan-turned");
            check_build(idxbuf, n, NULL, FXS_MODE_EXACT, 3 * n, "EXACT/fan-turned");
            if (nt >= 2) CHECK_EQ_U(g.verts, nt + 2);
            n = gen_strip(idxbuf, nt, 1, (int)(rep & 1));
            g = check_build(idxbuf, n, NULL, FXS_MODE_GL, 3 * n, "GL/strip-turned");
            check_build(idxbuf, n, NULL, FXS_MODE_EXACT, 3 * n, "EXACT/strip-turned");
            CHECK_EQ_U(g.verts, strip_cost(nt, rep & 1));
        }
    }
}

TEST(edge_cases_single_empty_degenerate_wrong_winding) {
    unsigned int one[3] = { 7, 8, 9 };
    unsigned int same_dir[6] = { 0, 1, 2, 1, 2, 3 };      /* shares 1->2 the SAME way */
    unsigned int degen[] = { 4, 4, 5,  4, 5, 6,  6, 6, 6,  5, 7, 6,  9, 9, 9 };
    unsigned int dup[] = { 0, 1, 2,  0, 1, 2,  2, 1, 0,  2, 1, 0 };
    built_t b;
    b = check_build(one, 1, NULL, FXS_MODE_GL, 3, "GL/one");
    CHECK_EQ_U(b.verts, 3);
    b = check_build(one, 0, NULL, FXS_MODE_GL, 3, "GL/empty");
    CHECK_EQ_U(b.verts, 0);
    b = check_build(same_dir, 2, NULL, FXS_MODE_GL, 6, "GL/same-direction edge");
    CHECK_EQ_U(b.tris, 2);   /* chaining them would reverse one winding */
    check_build(degen, 5, NULL, FXS_MODE_GL, 15, "GL/degenerate");
    check_build(degen, 5, NULL, FXS_MODE_EXACT, 15, "EXACT/degenerate");
    check_build(dup, 4, NULL, FXS_MODE_GL, 12, "GL/duplicates");
    check_build(dup, 4, NULL, FXS_MODE_EXACT, 12, "EXACT/duplicates");
}

TEST(run_length_cap_is_respected) {
    unsigned int maxv, n = gen_strip(idxbuf, 200, 0, 0);
    for (maxv = 3; maxv <= 20; maxv++) {
        built_t b = check_build(idxbuf, n, NULL, FXS_MODE_GL, maxv, "GL/cap");
        if (maxv == 3) CHECK_EQ_U(b.verts, 600);   /* nothing can share */
    }
    n = gen_fan(idxbuf, 200, 0);
    for (maxv = 3; maxv <= 20; maxv++)
        check_build(idxbuf, n, NULL, FXS_MODE_EXACT, maxv, "EXACT/cap");
}

TEST(random_soups_and_random_classes) {
    unsigned int rep;
    for (rep = 0; rep < 400; rep++) {
        unsigned int nt = 1 + rndn(300), pool = 3 + rndn(40), i;
        static unsigned char cls[20000];
        gen_soup(idxbuf, nt, pool);
        check_build(idxbuf, nt, NULL, FXS_MODE_GL, 3 + rndn(3 * nt), "GL/soup");
        check_build(idxbuf, nt, NULL, FXS_MODE_EXACT, 3 + rndn(3 * nt), "EXACT/soup");
        for (i = 0; i < nt; i++) cls[i] = (unsigned char)rndn(3);
        check_build(idxbuf, nt, cls, FXS_MODE_GL, 3 * nt, "GL/soup+cls");
        check_build(idxbuf, nt, cls, FXS_MODE_EXACT, 3 * nt, "EXACT/soup+cls");
        /* structured lists with random classes */
        nt = gen_q3_grid(idxbuf, 1 + rndn(12), 1 + rndn(6));
        for (i = 0; i < nt; i++) cls[i] = (unsigned char)(rndn(10) < 7 ? FXS_CHAIN : rndn(3));
        check_build(idxbuf, nt, cls, FXS_MODE_GL, 3 * nt, "GL/grid+cls");
        check_build(idxbuf, nt, cls, FXS_MODE_EXACT, 3 * nt, "EXACT/grid+cls");
    }
}

/* ------------------------------------------------------------------ */
/* the classifier and a pessimistic model of the setup unit            */

/* round x to `bits` significant bits, truncating or to nearest */
static float rb(double x, int bits, int trunc)
{
    int e;
    double m;
    if (x == 0.0) return 0.0f;
    m = frexp(x, &e);                 /* x = m * 2^e, 0.5 <= |m| < 1 */
    m = ldexp(m, bits);
    m = trunc ? (m < 0 ? ceil(m) : floor(m)) : nearbyint(m);
    return (float)ldexp(m, e - bits);
}

typedef struct { int bits, trunc_arith, trunc_snap; } hwmodel_t;
static const hwmodel_t models[4] = { {24, 0, 1}, {24, 0, 0}, {20, 1, 1}, {20, 1, 0} };

static float snap16(float v, int trunc)
{
    double s = (double)v * 16.0;
    s = trunc ? (s < 0 ? ceil(s) : floor(s)) : nearbyint(s);
    return (float)(s / 16.0);
}

/* the setup unit's area for a window (Glide's own expression, on the window
 * order), after the 1/16 snap, in reduced-precision arithmetic */
static float hw_area(const float *x, const float *y, tri_t w, hwmodel_t m)
{
    float X[3], Y[3], dxAB, dyAB, dxBC, dyBC, p1, p2;
    int k;
    for (k = 0; k < 3; k++) {
        X[k] = snap16(x[w.v[k]], m.trunc_snap);
        Y[k] = snap16(y[w.v[k]], m.trunc_snap);
    }
    dxAB = rb((double)X[0] - X[1], m.bits, m.trunc_arith);
    dyAB = rb((double)Y[0] - Y[1], m.bits, m.trunc_arith);
    dxBC = rb((double)X[1] - X[2], m.bits, m.trunc_arith);
    dyBC = rb((double)Y[1] - Y[2], m.bits, m.trunc_arith);
    p1 = rb((double)dxAB * dyBC, m.bits, m.trunc_arith);
    p2 = rb((double)dxBC * dyAB, m.bits, m.trunc_arith);
    return rb((double)p1 - p2, m.bits, m.trunc_arith);
}

/* the unit draws it: never at zero area; with culling, the sign of the
 * GL-oriented area (window sign flipped by the strip parity) decides */
static int hw_drawn(const float *x, const float *y, tri_t w, int pp, int cull, hwmodel_t m)
{
    float a = hw_area(x, y, w, m);
    int neg;
    if (a == 0.0f) return 0;
    neg = (a < 0.0f) ^ pp;
    if (cull == FXS_CULL_NEG && neg) return 0;
    if (cull == FXS_CULL_POS && !neg) return 0;
    return 1;
}

/* Glide's software cull (_grTriCull), IEEE single, vertices as given */
static int sw_passes(const float *x, const float *y, tri_t t, int cull)
{
    volatile float dxAB = x[t.v[0]] - x[t.v[1]], dyAB = y[t.v[0]] - y[t.v[1]];
    volatile float dxBC = x[t.v[1]] - x[t.v[2]], dyBC = y[t.v[1]] - y[t.v[2]];
    volatile float p1 = dxAB * dyBC, p2 = dxBC * dyAB;
    volatile float area = p1 - p2;
    if (cull == FXS_CULL_NONE) return 1;   /* no software cull without culling */
    if (area == 0.0f) return 0;
    if (cull == FXS_CULL_NEG && area < 0.0f) return 0;
    if (cull == FXS_CULL_POS && area > 0.0f) return 0;
    return 1;
}

/* today: software cull on the triangle as given, then the unit on the
 * window = the triangle as given, parity 0 */
static int today_drawn(const float *x, const float *y, tri_t t, int cull, hwmodel_t m)
{
    return sw_passes(x, y, t, cull) && hw_drawn(x, y, t, 0, cull, m);
}

static int classify(const float *x, const float *y, tri_t t, int cull)
{
    return fxs_classify(x[t.v[0]], y[t.v[0]], x[t.v[1]], y[t.v[1]],
                        x[t.v[2]], y[t.v[2]], cull);
}

TEST(classify_sign_convention_and_degenerates) {
    float x[8] = { 0, 10, 0, 5, 10, 0, 100, 50 }, y[8] = { 0, 0, 10, 5, 10, 0, 0, 0.1f };
    float nanv = NAN, infv = INFINITY;
    /* (0,0),(10,0),(0,10): Glide area = +100 */
    CHECK_EQ_I(classify(x, y, mk(0, 1, 2), FXS_CULL_NONE), FXS_CHAIN);
    CHECK_EQ_I(classify(x, y, mk(0, 1, 2), FXS_CULL_NEG), FXS_CHAIN);
    CHECK_EQ_I(classify(x, y, mk(0, 1, 2), FXS_CULL_POS), FXS_DROP);
    CHECK_EQ_I(classify(x, y, mk(0, 2, 1), FXS_CULL_NEG), FXS_DROP);   /* area -100 */
    CHECK_EQ_I(classify(x, y, mk(0, 2, 1), FXS_CULL_POS), FXS_CHAIN);
    CHECK_EQ_I(classify(x, y, mk(0, 2, 1), FXS_CULL_NONE), FXS_CHAIN);
    /* index-degenerate, collinear, a 0.1 px sliver 100 px long: ALONE */
    CHECK_EQ_I(classify(x, y, mk(0, 0, 1), FXS_CULL_NEG), FXS_ALONE);
    CHECK_EQ_I(classify(x, y, mk(0, 3, 4), FXS_CULL_NONE), FXS_ALONE);
    CHECK_EQ_I(classify(x, y, mk(5, 6, 7), FXS_CULL_NEG), FXS_ALONE);
    /* not a number, infinite, out of range: ALONE */
    CHECK_EQ_I(fxs_classify(nanv, 0, 10, 0, 0, 10, FXS_CULL_NEG), FXS_ALONE);
    CHECK_EQ_I(fxs_classify(0, 0, infv, 0, 0, 10, FXS_CULL_NEG), FXS_ALONE);
    CHECK_EQ_I(fxs_classify(0, 0, 10, 0, 0, 2097152.0f, FXS_CULL_NEG), FXS_ALONE);
    /* big coordinates are fine while the triangle is fat ... */
    CHECK_EQ_I(fxs_classify(0, 0, 900000.0f, 0, 0, 900000.0f, FXS_CULL_NONE), FXS_CHAIN);
    /* ... and a 10 x 1e6 needle is not robust (area 1e7, margin ~1.5e7) */
    CHECK_EQ_I(fxs_classify(0, 0, 10, 0, 0, 1000000.0f, FXS_CULL_NONE), FXS_ALONE);
}

/* a robust (classified CHAIN/DROP) triangle gets the same answer from the
 * unit in all six windows - three rotations at parity 0, three reflections
 * at parity 1 - and the same answer as today. Slivers are generated on
 * purpose; a naive edge-sharing rule is shown to break on some of them. */
TEST(classified_triangles_cull_the_same_in_every_window) {
    static float x[3 * 6000], y[3 * 6000];
    unsigned int i, chain = 0, drop = 0, alone = 0, naive_wrong = 0, naive_wrong_alone = 0;
    int cull, mi;
    for (i = 0; i < 6000; i++) {
        unsigned int a = 3 * i, b = a + 1, c = a + 2;
        x[a] = rndf(0, 1024); y[a] = rndf(0, 768);
        x[b] = rndf(0, 1024); y[b] = rndf(0, 768);
        if (i % 3 == 0) {   /* ordinary */
            x[c] = rndf(0, 1024); y[c] = rndf(0, 768);
        } else {            /* a sliver: c near the line ab */
            float t = rndf(-0.2f, 1.2f), off = rndf(-1.0f, 1.0f) * (i % 3 == 1 ? 0.05f : 2.0f);
            float dx = x[b] - x[a], dy = y[b] - y[a], l = sqrtf(dx * dx + dy * dy) + 1e-6f;
            x[c] = x[a] + t * dx - off * dy / l;
            y[c] = y[a] + t * dy + off * dx / l;
        }
    }
    for (cull = 0; cull <= 2; cull++)
        for (i = 0; i < 6000; i++) {
            tri_t t = mk(3 * i, 3 * i + 1, 3 * i + 2);
            tri_t win[6];
            int pp[6], cls = classify(x, y, t, cull), k, any_naive_wrong = 0;
            win[0] = t;                          pp[0] = 0;
            win[1] = mk(t.v[1], t.v[2], t.v[0]); pp[1] = 0;
            win[2] = mk(t.v[2], t.v[0], t.v[1]); pp[2] = 0;
            win[3] = mk(t.v[1], t.v[0], t.v[2]); pp[3] = 1;   /* odd strip window */
            win[4] = mk(t.v[0], t.v[2], t.v[1]); pp[4] = 1;
            win[5] = mk(t.v[2], t.v[1], t.v[0]); pp[5] = 1;
            if (cls == FXS_CHAIN) chain++;
            else if (cls == FXS_DROP) drop++;
            else alone++;
            CHECK(!(cull == FXS_CULL_NONE && cls == FXS_DROP), "DROP without culling");
            for (mi = 0; mi < 4; mi++) {
                const int td = today_drawn(x, y, t, cull, models[mi]);
                for (k = 0; k < 6; k++) {
                    const int d = hw_drawn(x, y, win[k], pp[k], cull, models[mi]);
                    if (cls == FXS_CHAIN) CHECK(d == 1, "CHAIN triangle culled in some window");
                    if (cls == FXS_DROP) CHECK(d == 0, "DROP triangle drawn in some window");
                    if (d != td) any_naive_wrong = 1;
                }
                if (cls == FXS_CHAIN) CHECK(td == 1, "CHAIN triangle not drawn today");
                if (cls == FXS_DROP) CHECK(td == 0, "DROP triangle drawn today");
            }
            if (any_naive_wrong) {
                naive_wrong++;
                naive_wrong_alone += (cls == FXS_ALONE);
            }
        }
    printf("        6000 triangles x 3 cull modes: %u chain, %u drop, %u alone;"
           " %u would cull differently in some window (all %u alone)\n",
           chain, drop, alone, naive_wrong, naive_wrong_alone);
    /* the old-buggy alternative - chain whatever shares an edge, let the unit
     * cull - really changes slivers: the classifier is not decoration */
    CHECK(naive_wrong > 0, "no sliver changed outcome - the test lost its teeth");
    CHECK_EQ_U(naive_wrong_alone, naive_wrong);
    CHECK(chain > 3000, "too few triangles share - the margin is too wide");
}

/* end to end: jittered grids with slivers and collapsed rows, every cull
 * mode, both modes: every input triangle is drawn by the runs exactly when
 * today's path draws it, under every unit model */
TEST(end_to_end_runs_draw_what_today_draws) {
    static float x[64 * 64], y[64 * 64];
    static unsigned char cls[20000];
    static unsigned char kind[20000], lnk[20000];
    static unsigned int len[20000], vtx[60000], nxt[20000];
    unsigned int rep, saved_gl = 0, saved_ex = 0, total = 0;
    for (rep = 0; rep < 300; rep++) {
        unsigned int w = 1 + rndn(20), h = 1 + rndn(8), nt, i, j, n, k;
        int cull = (int)rndn(3), mode, mi;
        for (i = 0; i <= h; i++)
            for (j = 0; j <= w; j++) {
                unsigned int v = i * (w + 1) + j;
                x[v] = 20.0f + j * rndf(0.5f, 40.0f) + rndf(-3, 3);
                y[v] = 20.0f + i * rndf(0.5f, 30.0f) + rndf(-3, 3);
                if (rndn(8) == 0) y[v] = 20.0f + i * 10.0f;                 /* collinear rows */
                if (rndn(16) == 0 && j) { x[v] = x[v - 1]; y[v] = y[v - 1]; }   /* coincident */
            }
        nt = gen_q3_grid(idxbuf, w, h);
        if (rndn(2)) {   /* mirror half the grids: the other cull sign */
            for (i = 0; i < (h + 1) * (w + 1); i++) x[i] = 2000.0f - x[i];
        }
        for (i = 0; i < nt; i++) {
            tri_t t = mk(idxbuf[3 * i], idxbuf[3 * i + 1], idxbuf[3 * i + 2]);
            cls[i] = (unsigned char)classify(x, y, t, cull);
        }
        for (mode = FXS_MODE_GL; mode <= FXS_MODE_EXACT; mode++) {
            fxs_stats st;
            drawn_t *d = g_drawn;
            fxs_build(idxbuf, nt, cls, mode, 3 * nt, lnk, nxt, kind, len, vtx, &st);
            n = expand(kind, len, st.runs, vtx, d);
            for (mi = 0; mi < 4; mi++) {
                for (i = 0, k = 0; i < nt; i++) {
                    tri_t t = mk(idxbuf[3 * i], idxbuf[3 * i + 1], idxbuf[3 * i + 2]);
                    const int td = today_drawn(x, y, t, cull, models[mi]);
                    int now;
                    if (cls[i] == FXS_DROP) {
                        now = 0;
                    } else {
                        CHECK(k < n, "ran out of drawn triangles");
                        if (k >= n) break;
                        CHECK(same_cyc(d[k].gl, t), "e2e: winding/order");
                        now = d[k].kind == FXS_TRIS
                            ? today_drawn(x, y, d[k].win, cull, models[mi])   /* Glide as today */
                            : hw_drawn(x, y, d[k].win, d[k].pp, cull, models[mi]);
                        k++;
                    }
                    if (now != td) {
                        fprintf(stderr, "    e2e: tri %u cls %d cull %d mode %d model %d: now %d today %d\n",
                                i, cls[i], cull, mode, mi, now, td);
                        CHECK(0, "the runs draw a different set of triangles than today");
                    }
                }
            }
            if (mode == FXS_MODE_GL) saved_gl += 3 * (st.strip_tris + st.fan_tris) - st.strip_verts - st.fan_verts;
            else saved_ex += 3 * (st.strip_tris + st.fan_tris) - st.strip_verts - st.fan_verts;
        }
        for (i = 0; i < nt; i++) total += (cls[i] != FXS_DROP);
    }
    printf("        jittered grids: %u drawn triangles, vertices saved %u (GL) / %u (EXACT) of %u\n",
           total, saved_gl, saved_ex, 3 * total);
}

/* what it saves on Quake III-shaped lists (informational + floors) */
TEST(vertices_saved_on_quake3_shapes) {
    struct { const char *name; unsigned int nt; } r[4];
    unsigned int nt, i, n = 0;
    built_t g, x;
    nt = gen_q3_grid(idxbuf, 8, 8);
    g = check_build(idxbuf, nt, NULL, FXS_MODE_GL, 3 * nt, "GL/grid8");
    x = check_build(idxbuf, nt, NULL, FXS_MODE_EXACT, 3 * nt, "EXACT/grid8");
    printf("        patch 8x8 (%u tris): independent %u verts, GL %u (-%u%%), EXACT %u (-%u%%)\n",
           nt, 3 * nt, g.verts, 100 - 100 * g.verts / (3 * nt), x.verts, 100 - 100 * x.verts / (3 * nt));
    CHECK(g.verts * 100 <= 3 * nt * 40, "a patch saved less than 60% in GL mode");
    CHECK(x.verts * 100 <= 3 * nt * 75, "a patch saved less than 25% in EXACT mode");
    /* a batch of 100 q3map quads (independent faces, the commonest world surface) */
    for (i = 0; i < 100; i++) {
        unsigned int base = 4 * i;
        idxbuf[n++] = base + 3; idxbuf[n++] = base + 0; idxbuf[n++] = base + 2;
        idxbuf[n++] = base + 2; idxbuf[n++] = base + 0; idxbuf[n++] = base + 1;
    }
    g = check_build(idxbuf, 200, NULL, FXS_MODE_GL, 600, "GL/quads");
    x = check_build(idxbuf, 200, NULL, FXS_MODE_EXACT, 600, "EXACT/quads");
    printf("        100 quads (200 tris): independent 600 verts, GL %u (-%u%%), EXACT %u\n",
           g.verts, 100 - 100 * g.verts / 600, x.verts);
    CHECK_EQ_U(g.verts, 400);
    CHECK_EQ_U(x.verts, 600);
    (void)r;
}

/* ------------------------------------------------------------------ */
/* the STRIPS report's arithmetic: 64-bit products                     */
TEST(report_arithmetic_takes_its_products_in_64_bits) {
    /* the first 0.1.87 build: (100 * saved) / most in 32-bit unsigned long,
     * which wraps once saved passes 42,949,672 per report - about 86,000
     * saved vertices a frame over its 500 frames */
    const unsigned int saved = 50000000u, most = 60000000u;
    const unsigned int old32 = (unsigned int)(100u * saved) / most;
    CHECK_EQ_U(old32, 11u);                                /* old: wrapped */
    CHECK_EQ_U(fxs_percent(saved, most, 0u), 83u);         /* new: right */
    CHECK_EQ_U(fxs_percent(4000u, 12000u, 0u), 33u);
    CHECK_EQ_U(fxs_percent(0u, 0u, 100u), 100u);           /* nothing drawn */
    CHECK_EQ_U(fxs_percent(4294967295u, 4294967295u, 0u), 100u);
    /* per-frame averages to a tenth, rounded to nearest (the first build
     * truncated to whole numbers: 4000/500 and 4064/500 both read 8) */
    CHECK_EQ_U(fxs_tenths(4000u, 500u), 80u);              /* 8.0 */
    CHECK_EQ_U(fxs_tenths(4064u, 500u), 81u);              /* 8.1 */
    CHECK_EQ_U(fxs_tenths(20u, 500u), 0u);                 /* 0.04 -> 0.0 */
    CHECK_EQ_U(fxs_tenths(25u, 500u), 1u);                 /* 0.05 -> 0.1 */
    CHECK_EQ_U(fxs_tenths(7u, 0u), 0u);                    /* no frames */
    /* 10 * n past 2^32: 500,000,000 over 500 frames is 1,000,000.0 */
    CHECK_EQ_U(fxs_tenths(500000000u, 500u), 10000000u);
    CHECK((unsigned int)(500000000u * 10u) / 500u != 10000000u,
          "the 32-bit product would have been right - the test lost its teeth");
}

MUNIT_MAIN("MesaFX shared-vertex runs (ICD 0.1.87, RETROGL_STRIPS)", {
    RUN(mode_parse_is_strict_and_default_off);
    RUN(kinds_and_cull_values_are_the_literals_glide_h_uses);
    RUN(old_cost_three_vertices_a_triangle_builder_with_sharing_off);
    RUN(q3_grid_rows_become_one_strip_each);
    RUN(q3map_zigzag_polygons);
    RUN(q3_quad_is_a_strip_in_gl_mode_and_independent_in_exact);
    RUN(q3map_trifans_pair_up);
    RUN(true_fans_and_strips_any_rotation_any_parity);
    RUN(edge_cases_single_empty_degenerate_wrong_winding);
    RUN(run_length_cap_is_respected);
    RUN(random_soups_and_random_classes);
    RUN(classify_sign_convention_and_degenerates);
    RUN(classified_triangles_cull_the_same_in_every_window);
    RUN(end_to_end_runs_draw_what_today_draws);
    RUN(vertices_saved_on_quake3_shapes);
    RUN(report_arithmetic_takes_its_products_in_64_bits);
})
