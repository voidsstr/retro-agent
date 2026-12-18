/* test_vcrsplash.c - what OUR Glide splash plugin draws and when it stops
 * (3dfxspl3.dll for our h5 glide3x; clean-room lane, fork
 * voidsstr/retro3dfx-glide branch retro3dfx-splash, glide3x/h5/glide3/splash/).
 *
 * The plugin replaces AmigaMerlin 3.1's 3dfxSpl3.dll with original art. Every
 * decision - the layout at each resolution, the geometry of every frame, the
 * fade, when a full play stops (time, frame cap, wall clock), the frame
 * pacing, single-frame grSplash(N) - is a function in vcrsplash_art.h. This
 * test includes THAT file: the fork clone's copy when this checkout has one,
 * else tests/native/vcrsplash_pin.h, which tests/python/test_vcrsplash.py
 * keeps byte-identical to it and to the vendored patch.
 *
 * Invariants a game depends on: nothing is drawn outside the rectangle Glide
 * passes (the screen), no frame overflows the DLL's static vertex buffer
 * (VS_MAX_TRIS), the last frames are black and nothing is drawn at or after
 * VS_DURATION_MS, and a full play cannot run away (frame cap + wall clock +
 * minimum frame time when swaps do not wait for the retrace).
 */
#include <string.h>
#include <math.h>
#include <stddef.h>
#include "munit.h"

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/splash/vcrsplash_art.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/splash/vcrsplash_art.h"
#    define VS_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide glide3x/h5/glide3/splash/vcrsplash_art.h"
#  endif
#endif
#ifndef VCRSPLASH_ART_H
#  include "vcrsplash_pin.h"
#  define VS_FROM "pinned copy: tests/native/vcrsplash_pin.h"
#endif

static vs_vert buf[VS_MAX_TRIS * 3 + 6];

static const float RES[][2] = {
    {320, 200}, {320, 240}, {400, 300}, {512, 384}, {640, 400}, {640, 480},
    {641, 479}, {800, 600}, {1024, 768}, {1152, 864}, {1280, 960}, {1280, 1024},
    {1600, 1200}, {1920, 1080}, {2048, 1536}, {2560, 1440},
};
#define NRES ((int)(sizeof RES / sizeof RES[0]))

/* lit-cell runs in the wordmark: the triangles it costs is 2 per run */
static int word_runs(void)
{
    int k, row, runs = 0;
    for (k = 0; k < VS_WORD_LEN; k++) {
        int g = vs_glyph(VS_WORD[k]), col;
        if (g < 0) continue;
        for (row = 0; row < VS_GLYPH_H; row++)
            for (col = 0; col < VS_GLYPH_W; col++) {
                int lit = (vs_font[g][row] >> (4 - col)) & 1;
                int prev = col ? (vs_font[g][row] >> (5 - col)) & 1 : 0;
                if (lit && !prev) runs++;
            }
    }
    return runs;
}

TEST(vertex_is_xy_at_0_rgb_at_8_twenty_bytes)
{
    /* vcrsplash.c sets grVertexLayout(XY, 0) and (RGB, 8) for this struct */
    CHECK_EQ_U(sizeof(vs_vert), 20);
    CHECK_EQ_U(offsetof(vs_vert, x), 0);
    CHECK_EQ_U(offsetof(vs_vert, y), 4);
    CHECK_EQ_U(offsetof(vs_vert, r), 8);
    CHECK_EQ_U(offsetof(vs_vert, b), 16);
}

TEST(font_covers_the_wordmark_and_is_5x7)
{
    int k, g, row, spaces = 0;
    CHECK_EQ_I((int)strlen(VS_WORD), VS_WORD_LEN);
    CHECK_EQ_I(VS_WORD_CELLS, 95);
    for (k = 0; k < VS_WORD_LEN; k++) {
        if (VS_WORD[k] == ' ') { spaces++; CHECK_EQ_I(vs_glyph(' '), -1); continue; }
        g = vs_glyph(VS_WORD[k]);
        CHECK(g >= 0 && g < 10, "a wordmark letter has no glyph");
        if (g < 0) continue;
        for (row = 0; row < VS_GLYPH_H; row++) CHECK(vs_font[g][row] <= 0x1F, "glyph wider than 5");
    }
    CHECK_EQ_I(spaces, 1);
    CHECK_EQ_I(vs_glyph('x'), -1);
    /* every glyph is left-right symmetric except C D E L N R (asymmetric by design) */
    for (g = 0; g < 10; g++) {
        int sym = 1;
        for (row = 0; row < VS_GLYPH_H; row++) {
            unsigned b = vs_font[g][row], m = 0;
            int c;
            for (c = 0; c < 5; c++) if (b & (1u << c)) m |= 0x10u >> c;
            if (m != b) sym = 0;
        }
        if (g == 0 || g == 1 || g == 6 || g == 9) CHECK(sym, "V/O/A/M must be symmetric");
    }
    /* the triangle bound covers the whole wordmark plus 4 tiles and the bar */
    CHECK(8 + 2 + 2 * word_runs() <= VS_MAX_TRIS, "VS_MAX_TRIS too small for the art");
    CHECK_EQ_I(word_runs(), 173);           /* 356 triangles a full frame */
}

TEST(fade_is_one_then_linear_to_zero)
{
    CHECK(vs_fade(0) == 1.f, "fade(0)");
    CHECK(vs_fade(VS_FADE_START_MS) == 1.f, "fade(start)");
    CHECK(fabsf(vs_fade(1400) - 0.5f) < 1e-6f, "fade(1400) = 0.5");
    CHECK(vs_fade(VS_DURATION_MS) == 0.f, "fade(end) = 0");
    CHECK(vs_fade(VS_DURATION_MS - 1) > 0.f, "fade(end-1) > 0");
    CHECK(vs_fade(0xFFFFFFFFu) == 0.f, "fade(huge) = 0");
    CHECK(vs_ease_out(0.f) == 0.f && vs_ease_out(1.f) == 1.f && vs_ease_out(2.f) == 1.f, "ease ends");
    CHECK(vs_ease_out(0.5f) > 0.5f, "ease-out is ahead of linear");
}

TEST(frame_mode_full_for_0_and_all_ones_else_single_clamped)
{
    unsigned t = 12345;
    CHECK_EQ_I(vs_frame_mode(0, &t), 1);            /* gsst.c doSplash passes 0 */
    CHECK_EQ_I(vs_frame_mode(0xFFFFFFFFu, &t), 1);  /* ~0 = all frames, as 3dfx documented */
    CHECK_EQ_I(vs_frame_mode(1, &t), 0);  CHECK_EQ_U(t, 16);
    CHECK_EQ_I(vs_frame_mode(60, &t), 0); CHECK_EQ_U(t, 1000);
    CHECK_EQ_I(vs_frame_mode(96, &t), 0); CHECK_EQ_U(t, 1600);
    /* the old trap: N*1000 overflowing 32 bits for a large N */
    CHECK_EQ_I(vs_frame_mode(0xFFFFFFFEu, &t), 0); CHECK_EQ_U(t, 1600);
    CHECK_EQ_I(vs_frame_mode(5000000u, &t), 0); CHECK_EQ_U(t, 1600);
    CHECK_EQ_I(vs_frame_mode(7, NULL), 0);
}

TEST(full_play_stops_on_time_frames_or_wall)
{
    CHECK_EQ_I(vs_continue(0, 0), 1);
    CHECK_EQ_I(vs_continue(VS_DURATION_MS - 1, 0), 1);
    CHECK_EQ_I(vs_continue(VS_DURATION_MS, 0), 0);
    CHECK_EQ_I(vs_continue(100, VS_MAX_FRAMES - 1), 1);
    CHECK_EQ_I(vs_continue(100, VS_MAX_FRAMES), 0);
    CHECK_EQ_I(vs_continue(0xFFFFFFF0u, 0), 0);     /* a clock that jumped */
    CHECK(VS_WALL_MS > VS_DURATION_MS, "wall after the end");
    /* the worst case a full play can last: every frame at the cap */
    CHECK(VS_MAX_FRAMES * VS_MIN_FRAME_MS >= VS_DURATION_MS, "pacing alone reaches the end");
}

TEST(pacing_sleeps_only_short_frames)
{
    CHECK_EQ_U(vs_pace_sleep(0), VS_MIN_FRAME_MS);
    CHECK_EQ_U(vs_pace_sleep(3), VS_MIN_FRAME_MS - 3);
    CHECK_EQ_U(vs_pace_sleep(VS_MIN_FRAME_MS), 0);
    CHECK_EQ_U(vs_pace_sleep(16), 0);               /* a 60 Hz retrace already paced it */
    CHECK_EQ_I(vs_can_play(0), 0);
    CHECK_EQ_I(vs_can_play(1), 0);                  /* single-buffered: no full play */
    CHECK_EQ_I(vs_can_play(2), 1);
    CHECK_EQ_I(vs_can_play(3), 1);
}

TEST(layout_fits_every_resolution)
{
    int i;
    for (i = 0; i < NRES; i++) {
        float w = RES[i][0], h = RES[i][1];
        vs_layout_t L = vs_layout(0, 0, w, h);
        CHECK(L.ok, "layout refused a real resolution");
        CHECK(L.cell >= 1.f && L.cell == (float)(int)L.cell, "cell is a whole pixel count");
        CHECK((float)VS_WORD_CELLS * L.cell <= w * 0.70f + 0.001f, "wordmark wider than 70%");
        CHECK((float)VS_BLOCK_CELLS * L.cell <= h * 0.80f + 0.001f, "block taller than 80%");
        CHECK(L.word_x >= 0 && L.word_x + VS_WORD_CELLS * L.cell <= w, "wordmark off screen");
        CHECK(L.bar_y + L.cell <= h, "bar off screen");
    }
    {
        vs_layout_t L = vs_layout(0, 0, 640, 480);
        CHECK(L.cell == 4.f, "640x480 cell = 4 px");
        L = vs_layout(0, 0, 1024, 768);
        CHECK(L.cell == 7.f, "1024x768 cell = 7 px");
    }
}

TEST(too_small_or_nonsense_rectangle_draws_nothing)
{
    static const float bad[][2] = { {64, 48}, {0, 480}, {640, 0}, {-640, 480}, {100000, 100000} };
    int i;
    for (i = 0; i < 5; i++) {
        vs_layout_t L = vs_layout(0, 0, bad[i][0], bad[i][1]);
        CHECK(!L.ok, "nonsense rectangle accepted");
        CHECK_EQ_I(vs_frame(&L, 600, buf, VS_MAX_TRIS), 0);
    }
    {
        vs_layout_t L = vs_layout(0, 0, NAN, 480);
        CHECK(!L.ok, "NaN width accepted");
    }
    CHECK_EQ_I(vs_frame(NULL, 600, buf, VS_MAX_TRIS), 0);
}

TEST(every_frame_stays_inside_the_rectangle_and_the_buffer)
{
    int i, maxn = 0, bad_pos = 0, bad_rgb = 0, empty_early = 0, drawn_late = 0;
    static const float off[][2] = { {0, 0}, {100, 50} };
    for (i = 0; i < NRES; i++) {
        int o;
        for (o = 0; o < 2; o++) {
            float x = off[o][0], y = off[o][1];
            vs_layout_t L = vs_layout(x, y, RES[i][0], RES[i][1]);
            unsigned t;
            for (t = 0; t <= VS_DURATION_MS + 50; t += (i == 5 ? 1 : 7)) {
                int n = vs_frame(&L, t, buf, VS_MAX_TRIS), v;
                if (n > maxn) maxn = n;
                if (t < VS_DURATION_MS && n == 0) empty_early++;
                if (t >= VS_DURATION_MS && n != 0) drawn_late++;
                for (v = 0; v < n * 3; v++) {
                    const vs_vert *p = &buf[v];
                    if (p->x < x || p->y < y || p->x > x + RES[i][0] || p->y > y + RES[i][1]) bad_pos++;
                    if (!(p->r >= 0 && p->r <= 255 && p->g >= 0 && p->g <= 255 && p->b >= 0 && p->b <= 255)) bad_rgb++;
                }
            }
        }
    }
    CHECK_EQ_I(bad_pos, 0);
    CHECK_EQ_I(bad_rgb, 0);
    CHECK_EQ_I(empty_early, 0);
    CHECK_EQ_I(drawn_late, 0);
    CHECK(maxn <= VS_MAX_TRIS, "a frame overflowed VS_MAX_TRIS");
    CHECK_EQ_I(maxn, 8 + 2 + 2 * word_runs());     /* everything on screen at once */
}

TEST(a_small_buffer_truncates_never_overflows)
{
    vs_layout_t L = vs_layout(0, 0, 640, 480);
    int n;
    buf[3 * 5].x = -12345.f;                         /* sentinel just past room for 5 */
    n = vs_frame(&L, 1100, buf, 5);
    CHECK(n <= 5, "wrote past max_tris");
    CHECK(buf[3 * 5].x == -12345.f, "sentinel overwritten");
}

TEST(timeline_tiles_letters_bar_fade)
{
    vs_layout_t L = vs_layout(0, 0, 640, 480);
    float c = L.cell, ts = VS_TILE_CELLS * c;
    int n0, n1, nprev = 0, t, k;
    /* t=0: the four tiles sit in the screen corners, dim, nothing else */
    n0 = vs_frame(&L, 0, buf, VS_MAX_TRIS);
    CHECK_EQ_I(n0, 8);
    CHECK(buf[0].x == 0 && buf[0].y == 0, "tile 0 starts top-left");
    CHECK(buf[6].x == 640 - ts && buf[6].y == 0, "tile 1 starts top-right");
    CHECK(buf[18].x == 640 - ts && buf[18].y == 480 - ts, "tile 3 starts bottom-right");
    CHECK(fabsf(buf[0].g - 200.f * 0.25f) < 0.01f, "tiles start at quarter brightness");
    /* t>=500: 2x2 block with a 2-cell gap, full brightness */
    n1 = vs_frame(&L, 500, buf, VS_MAX_TRIS);
    CHECK(n1 >= 8, "tiles present");
    CHECK(buf[0].x == L.logo_x && buf[0].y == L.logo_y, "tile 0 home");
    CHECK(buf[6].x == L.logo_x + 12 * c && buf[12].y == L.logo_y + 12 * c, "2x2 with gap");
    CHECK(buf[0].g == 200.f, "full brightness");
    CHECK(L.logo_y + VS_LOGO_CELLS * c < L.word_y, "tiles above the wordmark");
    /* the wordmark only ever grows until the fade */
    for (t = 0; t <= 1200; t += 5) {
        int n = vs_frame(&L, (unsigned)t, buf, VS_MAX_TRIS);
        CHECK(n >= nprev, "reveal went backwards");
        nprev = n;
    }
    CHECK_EQ_I(vs_frame(&L, 340, buf, VS_MAX_TRIS), 8);   /* before the first letter and the bar */
    /* fade: t=1400 is exactly half of t=1100 */
    {
        float a, b;
        vs_frame(&L, 1100, buf, VS_MAX_TRIS); a = buf[0].g;
        vs_frame(&L, 1400, buf, VS_MAX_TRIS); b = buf[0].g;
        CHECK(fabsf(b - a * 0.5f) < 0.01f, "half brightness at 1400 ms");
    }
    /* deterministic: the same t gives the same bytes */
    {
        static vs_vert a[VS_MAX_TRIS * 3], b[VS_MAX_TRIS * 3];
        int na = vs_frame(&L, 777, a, VS_MAX_TRIS), nb = vs_frame(&L, 777, b, VS_MAX_TRIS);
        CHECK(na == nb && memcmp(a, b, sizeof(vs_vert) * 3 * na) == 0, "not deterministic");
    }
    (void)k;
}

MUNIT_MAIN("vcrsplash (" VS_FROM ")",
    RUN(vertex_is_xy_at_0_rgb_at_8_twenty_bytes);
    RUN(font_covers_the_wordmark_and_is_5x7);
    RUN(fade_is_one_then_linear_to_zero);
    RUN(frame_mode_full_for_0_and_all_ones_else_single_clamped);
    RUN(full_play_stops_on_time_frames_or_wall);
    RUN(pacing_sleeps_only_short_frames);
    RUN(layout_fits_every_resolution);
    RUN(too_small_or_nonsense_rectangle_draws_nothing);
    RUN(every_frame_stays_inside_the_rectangle_and_the_buffer);
    RUN(a_small_buffer_truncates_never_overflows);
    RUN(timeline_tiles_letters_bar_fade);
)
