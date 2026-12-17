/* test_fxt1_encoder.c
 *
 * Guards the voodoo-cleanroom ICD 0.1.98 FXT1 encoder (fork retro3dfx-gl,
 * branch retro3dfx-098-fxt1 5dbd112, src/mesa/main/texcompress_fxt1.c
 * fxt1e_*; pinned verbatim in native/fxt1e_pin.h) against Mesa 6.2's own
 * DECODER and its old opaque encoder (native/fxt1_mesa_pin.h, both made
 * 64-bit clean and cross-checked against the fork's i686 build under wine).
 *
 * The bug it fixes: Mesa's MIXED0 picked each 4x4 microtile's endpoints as
 * the min/max texel of the ONE channel of largest variance and truncated
 * them to 5 bits, so a tile moving in two channels lost the second. On the
 * d3ref "uvid" face (64x64, R = column ramp, G = row ramp, B = 51) green came
 * back constant down each 4-texel column: mean error G -5.35 of 255, which
 * .124 showed as a -0.026 green bias on DOOM 3's cube faces.
 *
 * Asserts: the uvid round trip with the new encoder has |mean| < 1.0 in R and
 * G and a lower G RMSE and higher PSNR than the old one - and the OLD encoder
 * FAILS the bias bound (so the test can tell the two apart); the error each
 * mode function reports equals what Mesa's decoder actually decodes (the bit
 * layout, the green-LSB rule, MIXED1's 5:6 green, HI's 3-bit indices, CHROMA)
 * on thousands of random blocks; the alpha semantics: transparent black
 * stays transparent black, every other texel decodes opaque, a block with
 * true alpha is refused (left to Mesa's ALPHA encoder), an all-transparent
 * block is Mesa's exact bytes; smooth gradients gain >= 3 dB.
 */
#include "munit.h"
#include <stdlib.h>
#include <string.h>
#include <math.h>

#define MAX_COMP 4
#define N_TEXELS 32
#define ALPHA_TS 2
#include "fxt1e_pin.h"
#include "fxt1_mesa_pin.h"

/* Mesa's microtile order: input[0..15] = left 4x4 row by row, [16..31] right */
static void gather(const unsigned char *img, int w, int x, int y, int comps,
                   unsigned char in[32][4])
{
    int l, k, c;
    for (l = 0; l < 4; l++)
        for (k = 0; k < 8; k++) {
            int t = k < 4 ? k + l * 4 : 16 + (k - 4) + l * 4;
            for (c = 0; c < 4; c++)
                in[t][c] = c < comps ? img[((y + l) * w + x + k) * comps + c] : 255;
        }
}

typedef struct { double mean[3], rmse[3], psnr; } stats_t;

/* encode a w x h RGB image (new or old), decode with Mesa's decoder */
static stats_t roundtrip(const unsigned char *img, int w, int h, int use_new)
{
    unsigned char *d = calloc((size_t)(w / 8) * (h / 4), 16);
    double sum[3] = {0, 0, 0}, sq[3] = {0, 0, 0}, tot = 0;
    stats_t s;
    int x, y, c;
    for (y = 0; y < h; y += 4)
        for (x = 0; x < w; x += 8) {
            unsigned char in[32][4], *out = d + ((y / 4) * (w / 8) + x / 8) * 16;
            gather(img, w, x, y, 3, in);
            if (use_new)
                fxt1e_encode_block(in, 3, out);
            else
                fxp_mesa_mixed0(in, out);
        }
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++) {
            unsigned char o[4];
            fxp_decode_1(d, w, x, y, o);
            for (c = 0; c < 3; c++) {
                double e = (double)o[c] - img[(y * w + x) * 3 + c];
                sum[c] += e; sq[c] += e * e; tot += e * e;
            }
        }
    for (c = 0; c < 3; c++) {
        s.mean[c] = sum[c] / (w * h);
        s.rmse[c] = sqrt(sq[c] / (w * h));
    }
    s.psnr = 10 * log10(255.0 * 255.0 / (tot / (3.0 * w * h)));
    free(d);
    return s;
}

static unsigned char *uvid_face(void)
{
    static unsigned char img[64 * 64 * 3];
    int i, j;
    for (j = 0; j < 64; j++)
        for (i = 0; i < 64; i++) {
            img[(j * 64 + i) * 3 + 0] = (unsigned char)(255.0 * i / 63 + 0.5);
            img[(j * 64 + i) * 3 + 1] = (unsigned char)(255.0 * j / 63 + 0.5);
            img[(j * 64 + i) * 3 + 2] = 51;
        }
    return img;
}

TEST(uvid_face_green_bias_is_gone) {
    stats_t n = roundtrip(uvid_face(), 64, 64, 1);
    printf("    uvid new: mean R %+.2f G %+.2f B %+.2f  rmse %.2f %.2f %.2f  psnr %.2f\n",
           n.mean[0], n.mean[1], n.mean[2], n.rmse[0], n.rmse[1], n.rmse[2], n.psnr);
    CHECK(fabs(n.mean[1]) < 1.0, "green mean error within 1/255");
    CHECK(fabs(n.mean[0]) < 1.0, "red mean error within 1/255");
}

TEST(the_old_encoder_fails_the_same_bound) {
    stats_t o = roundtrip(uvid_face(), 64, 64, 0);
    printf("    uvid old: mean R %+.2f G %+.2f B %+.2f  rmse %.2f %.2f %.2f  psnr %.2f\n",
           o.mean[0], o.mean[1], o.mean[2], o.rmse[0], o.rmse[1], o.rmse[2], o.psnr);
    CHECK(fabs(o.mean[1]) >= 1.0, "Mesa's MIXED0 must show the green bias (-5.35 measured)");
    CHECK(o.mean[1] < -5.0 && o.mean[1] > -5.7, "the measured -5.35");
}

TEST(uvid_rmse_and_psnr_improve) {
    stats_t o = roundtrip(uvid_face(), 64, 64, 0), n = roundtrip(uvid_face(), 64, 64, 1);
    CHECK(n.rmse[1] < 0.7 * o.rmse[1], "green RMSE well below the old (7.07 -> 3.9)");
    CHECK(n.psnr > o.psnr + 3.0, "PSNR +3 dB or more (35.00 -> 38.5)");
}

TEST(smooth_gradients_gain_3db) {
    static unsigned char img[256 * 256 * 3];
    int i, j;
    for (j = 0; j < 256; j++)
        for (i = 0; i < 256; i++) {
            double a = i / 255.0, b = j / 255.0;
            img[(j * 256 + i) * 3 + 0] = (unsigned char)(255 * a * (1 - b));
            img[(j * 256 + i) * 3 + 1] = (unsigned char)(255 * b);
            img[(j * 256 + i) * 3 + 2] = (unsigned char)(255 * (1 - a));
        }
    {
        stats_t o = roundtrip(img, 256, 256, 0), n = roundtrip(img, 256, 256, 1);
        int c;
        printf("    bilinear: psnr old %.2f new %.2f\n", o.psnr, n.psnr);
        CHECK(n.psnr > o.psnr + 3.0, "bilinear gradient +3 dB");
        for (c = 0; c < 3; c++)
            CHECK(fabs(n.mean[c]) < 0.5, "no channel biased by half a step");
    }
}

static unsigned rng = 2026;
static unsigned rnd(void) { rng = rng * 1103515245u + 12345u; return (rng >> 16) & 0x7fff; }

/* a random block: noise, a gradient, a few colours, or a gradient + noise */
static void random_block(unsigned char in[32][4])
{
    int kind = rnd() % 4, k, c, base[3], d[3];
    for (c = 0; c < 3; c++) { base[c] = rnd() % 256; d[c] = (int)(rnd() % 61) - 30; }
    for (k = 0; k < 32; k++) {
        int x = (k & 3) + (k >= 16 ? 4 : 0), y = (k & 15) >> 2, p = rnd() % 4;
        for (c = 0; c < 3; c++) {
            int v;
            if (kind == 0) v = rnd() % 256;
            else if (kind == 1) v = base[c] + d[c] * x / 4 + d[(c + 1) % 3] * y / 3;
            else if (kind == 2) v = p * 70 + base[c] / (p + 1);    /* <= 4 colours */
            else v = base[c] + d[c] * (x + y) / 6 + (int)(rnd() % 9) - 4;
            in[k][c] = (unsigned char)(v < 0 ? 0 : v > 255 ? 255 : v);
        }
        in[k][3] = 255;
    }
}

/* the summed squared RGB error of a block as Mesa's decoder decodes it */
static int decoded_sse(const unsigned char blk[16], unsigned char in[32][4], int tblack_ok)
{
    int k, c, sse = 0;
    for (k = 0; k < 32; k++) {
        int x = (k & 3) + (k >= 16 ? 4 : 0), y = (k & 15) >> 2;
        unsigned char o[4];
        fxp_decode_1(blk, 8, x, y, o);
        if (tblack_ok && !(in[k][0] | in[k][1] | in[k][2] | in[k][3])) {
            if (o[0] | o[1] | o[2] | o[3]) return -1;   /* must stay transparent black */
            continue;
        }
        if (o[3] != 255) return -2;                     /* must decode opaque */
        for (c = 0; c < 3; c++) { int e = o[c] - in[k][c]; sse += e * e; }
    }
    return sse;
}

TEST(every_mode_reports_the_error_the_decoder_decodes) {
    int it, tb[32] = {0}, bad = 0, chroma = 0;
    for (it = 0; it < 4000; it++) {
        unsigned char in[32][4], out[16];
        unsigned int w[4];
        int e;
        random_block(in);
        e = fxt1e_mixed(FXT1E_MIXED0, in, tb, w); fxt1e_store(w, out);
        bad += decoded_sse(out, in, 0) != e;
        CHECK_EQ_U(fxp_sel(out, 125) & 4, 4);           /* mode "1??" */
        CHECK_EQ_U(fxp_sel(out, 124) & 1, 0);           /* MIXED0: alpha bit 0 */
        e = fxt1e_hi(in, tb, w, 1 << 30); fxt1e_store(w, out);
        bad += decoded_sse(out, in, 0) != e;
        CHECK_EQ_U(fxp_sel(out, 126) & 3, 0);           /* HI: "00?" */
        e = fxt1e_chroma(in, w);
        if (e >= 0) {
            fxt1e_store(w, out);
            bad += decoded_sse(out, in, 0) != e;
            CHECK_EQ_U(fxp_sel(out, 125) & 7, 2);       /* CHROMA: "010" */
            chroma++;
        }
    }
    printf("    4000 random blocks, %d also as CHROMA: %d mismatches\n", chroma, bad);
    CHECK(chroma > 500, "the few-colour blocks reached CHROMA");
    CHECK_EQ_U(bad, 0);
}

TEST(transparent_black_stays_transparent_and_the_rest_opaque) {
    int it, bad = 0;
    for (it = 0; it < 3000; it++) {
        unsigned char in[32][4], out[16];
        unsigned int w[4];
        int tb[32], k, n = 0, e;
        random_block(in);
        for (k = 0; k < 32; k++) {
            tb[k] = (int)(rnd() % 4) == 0 || (it % 50 == 0 && k < 16);  /* incl. an empty tile */
            if (tb[k]) { memset(in[k], 0, 4); n++; }
        }
        if (n == 0 || n == 32) continue;
        e = fxt1e_mixed(FXT1E_MIXED1, in, tb, w); fxt1e_store(w, out);
        bad += decoded_sse(out, in, 1) != e;
        CHECK_EQ_U(fxp_sel(out, 124) & 1, 1);           /* MIXED1: alpha bit 1 */
        e = fxt1e_hi(in, tb, w, 1 << 30); fxt1e_store(w, out);
        bad += decoded_sse(out, in, 1) != e;
        CHECK(fxt1e_encode_block(in, 4, out) == 0, "a transparent-black block is ours");
        CHECK(decoded_sse(out, in, 1) >= 0, "the chosen block keeps the alpha semantics");
    }
    CHECK_EQ_U(bad, 0);
}

TEST(true_alpha_is_left_to_mesa_and_all_transparent_is_mesas_bytes) {
    unsigned char in[32][4], out[16], want[16];
    int k;
    for (k = 0; k < 32; k++) { in[k][0] = in[k][1] = in[k][2] = 200; in[k][3] = 255; }
    in[7][3] = 252;                                     /* below 255 - ALPHA_TS */
    CHECK(fxt1e_encode_block(in, 4, out) == -1, "true alpha -> Mesa's ALPHA encoder");
    in[7][3] = 253;                                     /* deemed opaque, as Mesa */
    CHECK(fxt1e_encode_block(in, 4, out) == 0, "253 counts as opaque");
    in[7][3] = 252;
    CHECK(fxt1e_encode_block(in, 3, out) == 0, "RGB input never has alpha");
    memset(in, 0, sizeof(in));
    memset(want, 0xff, 12); memset(want + 12, 0, 4);    /* Mesa: cc[0..2] = -1, cc[3] = 0 */
    CHECK(fxt1e_encode_block(in, 4, out) == 0, "all transparent");
    CHECK(memcmp(out, want, 16) == 0, "Mesa's all-transparent block, byte for byte");
}

TEST(the_green_lsb_rule_needs_the_swap_and_survives_it) {
    /* a tile whose best greens have different LSBs while its first texel
     * wants a low index: the encoder must swap - checked by decoding */
    int it, swapped = 0, bad = 0, tb[32] = {0};
    for (it = 0; it < 2000; it++) {
        unsigned char in[32][4], out[16];
        unsigned int w[4];
        int e;
        random_block(in);
        e = fxt1e_mixed(FXT1E_MIXED0, in, tb, w); fxt1e_store(w, out);
        bad += decoded_sse(out, in, 0) != e;
        /* col0's green LSB = glsb ^ selb: count the blocks where it is 1 while
         * glsb is 0 or the reverse, i.e. the two greens' LSBs differ */
        swapped += (int)(((fxp_sel(out, 125) ^ fxp_sel(out, 1)) & 1) != (fxp_sel(out, 125) & 1));
    }
    CHECK_EQ_U(bad, 0);
    CHECK(swapped > 100, "blocks with differing green LSBs exist and decode right");
}

MUNIT_MAIN("voodoo-cleanroom ICD 0.1.98 FXT1 encoder (fork retro3dfx-098-fxt1)", {
    RUN(uvid_face_green_bias_is_gone);
    RUN(the_old_encoder_fails_the_same_bound);
    RUN(uvid_rmse_and_psnr_improve);
    RUN(smooth_gradients_gain_3db);
    RUN(every_mode_reports_the_error_the_decoder_decodes);
    RUN(transparent_black_stays_transparent_and_the_rest_opaque);
    RUN(true_alpha_is_left_to_mesa_and_all_transparent_is_mesas_bytes);
    RUN(the_green_lsb_rule_needs_the_swap_and_survives_it);
})
