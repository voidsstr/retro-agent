/* test_h5_glide_osd.c
 *
 * OUR h5 (Voodoo 4/5) Glide's on-screen statistics overlay, FX_GLIDE_OSD
 * (fork voidsstr/retro3dfx-glide, branch retro3dfx-osd, glide3x/h5/glide3/src/
 * gosd.h + gcaps.h - clean-room lane, NOT the vintage retro-3dfx Glide). The
 * DLL glue (gosd.c) and the hook sites are pinned by
 * tests/python/test_h5_glide_osd.py; this file compiles THE HEADERS
 * THEMSELVES - the true source when this checkout's fork clone carries them
 * (voodoo-cleanroom/build/retro3dfx-glide), else the byte-identical pins
 * gosd_pin.h / gcaps_pin.h beside this file.
 *
 * What the overlay draws is a list of rectangles (each one a two-triangle fan
 * on the card). The checks here render that list into a buffer with a model
 * of the card's coverage rule (a pixel is inside [x0,x1) x [y0,y1) - the
 * top-left rule for axis-aligned edges on integer coordinates) and compare it
 * pixel for pixel with what it must show:
 *   (a) every glyph's rectangles cover exactly its lit font pixels, never
 *       twice (a translucent pixel drawn twice would darken), <= 21 of them -
 *       for the whole font and for thousands of random 5x7 bitmaps;
 *   (b) the text of a frame, laid out in each corner at each scale, draws each
 *       character cell as its glyph magnified by the scale, inside the panel,
 *       inside the screen, with no text rectangle overlapping another; the
 *       lower-left origin's mirrored rows land on the same screen pixels;
 *   (c) the switch parsers (the values the panel writes, and junk), the
 *       session and frame gates (anti-aliasing refused), the hotkey - both
 *       GetAsyncKeyState bits, through a model of Win32's async key state, so
 *       a press and release between two swaps (the agent's UIKEY) toggles,
 *       a held key toggles once and a press from before the session does not
 *       (7889f81's high-bit-only edge is kept here to show what it missed);
 *   (d) the statistics window: fps, average and longest frame time, per-frame
 *       triangles/downloads/KB, counter wrap and reset, a timer that goes
 *       back, no timer;
 *   (e) the text formatting and its caps (a line never passes 24 columns);
 *   (f) the register values the overlay draws with and which of the game's
 *       registers it touches (fog/stencil/combine only when they must change;
 *       fogMode bit by bit against literal positions), the clip words Glide
 *       itself writes for a full-screen window, the FIFO cost of a frame;
 *   (g) the capability markers (gcaps.h) are well formed, every CAP value is
 *       one its parser knows, every DEFAULT is what the parser returns for an
 *       absent variable, and the 3dfx Control Panel's own scanner
 *       (scripts/3dfx/3dfxctl/ctl_logic.h ctl_caps_collect, which takes a
 *       marker only as a whole NUL-delimited C string) collects all twelve
 *       from the blob whatever bytes the linker puts before and after it -
 *       and misses one in 7889f81's layout (separate literals, one right after
 *       a pointer table). tests/python/test_h5_glide_osd.py runs the same
 *       scanner over the built DLLs.
 */
#include "munit.h"
#include <stdlib.h>
#include <string.h>

/* gcaps.h DEFINES the build's one capability table only where GCAPS_DEFINE is
 * set (gosd.c in the DLL; this test here) - elsewhere it is an extern (094g
 * integration, 2026-12-16). The standalone branch's gcaps.h ignores it. */
#define GCAPS_DEFINE

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gosd.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gosd.h"
#    define GOSD_FROM "true source: voodoo-cleanroom/build/retro3dfx-glide gosd.h"
#  endif
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gcaps.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/gcaps.h"
#    define GCAPS_FROM "true source: gcaps.h"
#  endif
#endif
#ifndef GOSD_H
#  include "gosd_pin.h"
#  define GOSD_FROM "pinned copy: tests/native/gosd_pin.h"
#endif
#ifndef GCAPS_H
#  include "gcaps_pin.h"
#  define GCAPS_FROM "pinned copy: tests/native/gcaps_pin.h"
#endif
/* the 3dfx Control Panel's capability scanner, true source */
#include "../../scripts/3dfx/3dfxctl/ctl_logic.h"

/* ---- the card model: rasterise rectangles into a counter buffer ---------- */
static unsigned char *canvas_new(int w, int h)
{
    return (unsigned char *) calloc((size_t) w * h, 1);
}

/* returns the number of pixels a rectangle put outside the canvas */
static int raster(unsigned char *buf, int w, int h, const gosd_rect_t *r, int n)
{
    int i, x, y, outside = 0;
    for (i = 0; i < n; i++) {
        for (y = r[i].y0; y < r[i].y1; y++)
            for (x = r[i].x0; x < r[i].x1; x++) {
                if (x < 0 || y < 0 || x >= w || y >= h) { outside++; continue; }
                if (buf[y * w + x] < 255) buf[y * w + x]++;
            }
    }
    return outside;
}

static int glyph_lit(const unsigned char rows[GOSD_GH], int x, int y)
{
    return (rows[y] >> (GOSD_GW - 1 - x)) & 1;
}

/* ==== (a) glyph rectangles ================================================ */
static int check_cover(const unsigned char rows[GOSD_GH], const gosd_rect_t *r, int n,
                       char *why, size_t whylen)
{
    unsigned char buf[GOSD_GW * GOSD_GH];
    int x, y, i;

    memset(buf, 0, sizeof buf);
    for (i = 0; i < n; i++) {
        if (r[i].x0 < 0 || r[i].y0 < 0 || r[i].x1 > GOSD_GW || r[i].y1 > GOSD_GH ||
            r[i].x0 >= r[i].x1 || r[i].y0 >= r[i].y1) {
            snprintf(why, whylen, "rect %d out of the cell or empty", i);
            return 0;
        }
    }
    raster(buf, GOSD_GW, GOSD_GH, r, n);
    for (y = 0; y < GOSD_GH; y++)
        for (x = 0; x < GOSD_GW; x++) {
            if (buf[y * GOSD_GW + x] > 1) {
                snprintf(why, whylen, "pixel %d,%d drawn %d times", x, y, buf[y * GOSD_GW + x]);
                return 0;
            }
            if (buf[y * GOSD_GW + x] != glyph_lit(rows, x, y)) {
                snprintf(why, whylen, "pixel %d,%d is %d, the glyph says %d", x, y,
                         buf[y * GOSD_GW + x], glyph_lit(rows, x, y));
                return 0;
            }
        }
    return 1;
}

TEST(every_glyph_is_covered_exactly_once_by_both_covers)
{
    int g, worst = 0, total = 0;
    char why[96];

    for (g = 0; g < 64; g++) {
        gosd_rect_t h[GOSD_GLYPH_MAXRECTS], v[GOSD_GLYPH_MAXRECTS], best[GOSD_GLYPH_MAXRECTS];
        const int nh = gosd_cover(gosd_font[g], 1, h);
        const int nv = gosd_cover(gosd_font[g], 0, v);
        const int nb = gosd_glyph_rects(gosd_font[g], best);
        int ok;

        ok = check_cover(gosd_font[g], h, nh, why, sizeof why);
        if (!ok) fprintf(stderr, "    glyph '%c' horizontal: %s\n", 32 + g, why);
        CHECK(ok, "horizontal cover is exact");
        ok = check_cover(gosd_font[g], v, nv, why, sizeof why);
        if (!ok) fprintf(stderr, "    glyph '%c' vertical: %s\n", 32 + g, why);
        CHECK(ok, "vertical cover is exact");
        ok = check_cover(gosd_font[g], best, nb, why, sizeof why);
        CHECK(ok, "the chosen cover is exact");
        CHECK_EQ_I(nb, nv < nh ? nv : nh);
        CHECK(nb <= GOSD_GLYPH_MAXRECTS, "within the bound");
        if (nb > worst) worst = nb;
        total += nb;
    }
    printf("        font: %d rectangles for 64 glyphs, the most for one glyph %d\n", total, worst);
}

TEST(random_bitmaps_are_covered_exactly_once)
{
    unsigned long long s = 0x243f6a8885a308d3ull;
    int t, y, bad = 0, worst = 0;
    char why[96];

    for (t = 0; t < 20000; t++) {
        unsigned char rows[GOSD_GH];
        gosd_rect_t r[GOSD_GLYPH_MAXRECTS];
        int n;
        for (y = 0; y < GOSD_GH; y++) {
            s ^= s << 13; s ^= s >> 7; s ^= s << 17;
            rows[y] = (unsigned char) (s & 0x1f);
        }
        if (t == 0) for (y = 0; y < GOSD_GH; y++) rows[y] = 0x15;        /* 3 runs per row */
        if (t == 1) for (y = 0; y < GOSD_GH; y++) rows[y] = (y & 1) ? 0x0a : 0x15;
        if (t == 2) for (y = 0; y < GOSD_GH; y++) rows[y] = 0x1f;
        if (t == 3) for (y = 0; y < GOSD_GH; y++) rows[y] = 0;
        n = gosd_glyph_rects(rows, r);
        if (!check_cover(rows, r, n, why, sizeof why)) {
            if (bad++ < 3) fprintf(stderr, "    random bitmap %d: %s\n", t, why);
        }
        if (n > worst) worst = n;
    }
    CHECK_EQ_I(bad, 0);
    CHECK(worst <= GOSD_GLYPH_MAXRECTS, "never more than GOSD_GLYPH_MAXRECTS");
    printf("        20000 random 5x7 bitmaps: exact, at most %d rectangles\n", worst);
}

TEST(font_is_upper_case_and_distinct)
{
    int i, j, y;
    for (i = 0; i < 64; i++)
        for (y = 0; y < GOSD_GH; y++)
            CHECK((gosd_font[i][y] & ~0x1f) == 0, "5 columns only");
    /* digits and letters never share a bitmap */
    for (i = '0'; i <= 'Z'; i++) {
        if (i > '9' && i < 'A') continue;
        for (j = i + 1; j <= 'Z'; j++) {
            if (j > '9' && j < 'A') continue;
            if (memcmp(gosd_glyph(i), gosd_glyph(j), GOSD_GH) == 0) {
                fprintf(stderr, "    '%c' and '%c' are drawn the same\n", i, j);
                CHECK(0, "distinct glyphs");
            }
        }
    }
    CHECK(gosd_glyph('a') == gosd_glyph('A'), "lower case is drawn as upper case");
    CHECK(gosd_glyph('z') == gosd_glyph('Z'), "lower case is drawn as upper case");
    CHECK(gosd_glyph(0x80) == gosd_glyph('?'), "out of range is '?'");
    CHECK(gosd_glyph('{') == gosd_glyph('?'), "out of range is '?'");
    CHECK(gosd_glyph(7) == gosd_glyph('?'), "control characters are '?'");
    for (y = 0; y < GOSD_GH; y++)
        CHECK_EQ_U(gosd_glyph(' ')[y], 0);
}

/* ==== (b) layout, the frame's rectangles, the y flip ====================== */
TEST(scale_follows_the_screen_height)
{
    CHECK_EQ_I(gosd_scale(200), 1);
    CHECK_EQ_I(gosd_scale(480), 1);
    CHECK_EQ_I(gosd_scale(599), 1);
    CHECK_EQ_I(gosd_scale(600), 2);
    CHECK_EQ_I(gosd_scale(768), 2);
    CHECK_EQ_I(gosd_scale(949), 2);
    CHECK_EQ_I(gosd_scale(960), 3);
    CHECK_EQ_I(gosd_scale(1024), 3);
    CHECK_EQ_I(gosd_scale(1200), 3);
    CHECK_EQ_I(gosd_scale(1536), 4);
    CHECK_EQ_I(gosd_scale(2048), 4);
    CHECK_EQ_I(gosd_scale(0), 1);
}

TEST(layout_puts_the_panel_in_each_corner)
{
    gosd_layout_t L;
    /* 1024x768, scale 2: 6 lines x 18 cols -> panel (18*6-1+4)*2 = 222 x (6*9-2+4)*2 = 112 */
    CHECK_EQ_I(gosd_layout(1024, 768, GOSD_POS_TL, 6, 18, &L), 1);
    CHECK_EQ_I(L.scale, 2);
    CHECK_EQ_I(L.lines, 6); CHECK_EQ_I(L.cols, 18);
    CHECK_EQ_I(L.px0, 8);   CHECK_EQ_I(L.py0, 8);
    CHECK_EQ_I(L.px1 - L.px0, 222); CHECK_EQ_I(L.py1 - L.py0, 112);
    CHECK_EQ_I(L.tx, 12);   CHECK_EQ_I(L.ty, 12);
    gosd_layout(1024, 768, GOSD_POS_TR, 6, 18, &L);
    CHECK_EQ_I(L.px1, 1024 - 8); CHECK_EQ_I(L.py0, 8);
    gosd_layout(1024, 768, GOSD_POS_BL, 6, 18, &L);
    CHECK_EQ_I(L.px0, 8); CHECK_EQ_I(L.py1, 768 - 8);
    gosd_layout(1024, 768, GOSD_POS_BR, 6, 18, &L);
    CHECK_EQ_I(L.px1, 1024 - 8); CHECK_EQ_I(L.py1, 768 - 8);
    /* 640x480 scale 1, one line "FPS 123.4" (9 cols): 57 x 11 at 4,4 */
    gosd_layout(640, 480, GOSD_POS_TL, 1, 9, &L);
    CHECK_EQ_I(L.scale, 1);
    CHECK_EQ_I(L.px0, 4); CHECK_EQ_I(L.py0, 4);
    CHECK_EQ_I(L.px1 - L.px0, 9 * 6 - 1 + 4); CHECK_EQ_I(L.py1 - L.py0, 9 - 2 + 4);
}

TEST(layout_cuts_what_does_not_fit_and_refuses_nothing_fitting)
{
    gosd_layout_t L;
    /* 100x40 at scale 1: margin 4 each side -> panel <= 92 x 32 */
    CHECK_EQ_I(gosd_layout(100, 40, GOSD_POS_TL, 6, 24, &L), 1);
    CHECK(gosd_panel_w(L.cols, 1) + 8 <= 100, "width fits");
    CHECK(gosd_panel_h(L.lines, 1) + 8 <= 40, "height fits");
    CHECK_EQ_I(L.cols, 14);     /* 14*6-1+4 = 87 <= 92; 15 columns = 93 */
    CHECK_EQ_I(L.lines, 3);     /* 3*9-2+4 = 29 <= 32; 4 lines = 38 */
    CHECK_EQ_I(gosd_layout(10, 10, GOSD_POS_TL, 1, 5, &L), 0);
    CHECK_EQ_I(L.lines, 0); CHECK_EQ_I(L.cols, 0);
    CHECK_EQ_I(gosd_layout(1024, 768, GOSD_POS_TL, 0, 10, &L), 0);
    CHECK_EQ_I(gosd_layout(1024, 768, GOSD_POS_TL, 1, 0, &L), 0);
    /* more than the caps asks for: clamped */
    CHECK_EQ_I(gosd_layout(1600, 1200, GOSD_POS_TL, 99, 99, &L), 1);
    CHECK_EQ_I(L.lines, GOSD_MAXLINES); CHECK_EQ_I(L.cols, GOSD_MAXCOLS);
}

/* Render a frame's list and check every pixel against the text. Returns the
 * rectangle count. */
static int check_frame(char lines[GOSD_MAXLINES][GOSD_MAXCOLS + 1], int nlines,
                       unsigned w, unsigned h, int pos)
{
    static gosd_rect_t r[GOSD_MAXRECTS];
    gosd_layout_t L;
    unsigned char *text, *panel;
    int n, i, j, x, y, bad = 0;

    n = gosd_build(lines, nlines, w, h, pos, r, GOSD_MAXRECTS, &L);
    CHECK(n >= 1, "something is drawn");
    if (n < 1) return 0;
    /* [0] is the panel = the layout's */
    CHECK_EQ_I(r[0].x0, L.px0); CHECK_EQ_I(r[0].y0, L.py0);
    CHECK_EQ_I(r[0].x1, L.px1); CHECK_EQ_I(r[0].y1, L.py1);
    CHECK(L.px0 >= 0 && L.py0 >= 0 && L.px1 <= (int) w && L.py1 <= (int) h, "panel on screen");
    text = canvas_new((int) w, (int) h);
    panel = canvas_new((int) w, (int) h);
    CHECK_EQ_I(raster(panel, (int) w, (int) h, r, 1), 0);
    CHECK_EQ_I(raster(text, (int) w, (int) h, r + 1, n - 1), 0);
    for (i = 1; i < n; i++)
        CHECK(r[i].x0 >= L.px0 && r[i].x1 <= L.px1 && r[i].y0 >= L.py0 && r[i].y1 <= L.py1,
              "text inside the panel");
    /* every panel pixel (the text is inside the panel, checked above): text
     * drawn at most once, exactly where the glyphs are lit */
    for (y = L.py0; y < L.py1; y++)
        for (x = L.px0; x < L.px1; x++) {
            int want = 0;
            const int t = text[y * w + x];
            if (x >= L.tx && y >= L.ty) {
                const int s = L.scale;
                const int cx = (x - L.tx) / s, cy = (y - L.ty) / s;
                const int col = cx / GOSD_CW, line = cy / GOSD_LH;
                const int gx = cx % GOSD_CW, gy = cy % GOSD_LH;
                if (line < L.lines && col < L.cols && gx < GOSD_GW && gy < GOSD_GH &&
                    col < (int) strlen(lines[line]))
                    want = glyph_lit(gosd_glyph((unsigned char) lines[line][col]), gx, gy);
            }
            if (t > 1 || t != want) {
                if (bad++ < 3)
                    fprintf(stderr, "    %ux%u pos %d: pixel %d,%d text %d want %d\n",
                            w, h, pos, x, y, t, want);
            }
            if (t && !panel[y * w + x]) bad++;
        }
    CHECK_EQ_I(bad, 0);
    free(text);
    free(panel);
    (void) j;
    return n;
}

TEST(a_frame_draws_exactly_its_text_in_every_corner_and_scale)
{
    static const unsigned modes[][2] = {
        {640, 480}, {800, 600}, {1024, 768}, {1280, 1024}, {1600, 1200}, {512, 384}, {320, 240}
    };
    char lines[GOSD_MAXLINES][GOSD_MAXCOLS + 1];
    gosd_view_t v;
    int m, pos, n;

    memset(&v, 0, sizeof v);
    v.valid = 1; v.fps10 = 1479; v.ms10 = 68; v.max10 = 121; v.tris = 23456;
    v.texdl = 3; v.texkb = 12; v.chips = 4; v.sli = 4; v.samples = 1;
    v.width = 1024; v.height = 768; v.bpp = 16;
    for (m = 0; m < (int) (sizeof modes / sizeof modes[0]); m++)
        for (pos = GOSD_POS_TL; pos <= GOSD_POS_BR; pos++) {
            n = gosd_format(GOSD_FULL, &v, lines);
            check_frame(lines, n, modes[m][0], modes[m][1], pos);
            n = gosd_format(GOSD_FPS, &v, lines);
            check_frame(lines, n, modes[m][0], modes[m][1], pos);
        }
    /* every character the font has, at the widest */
    {
        int i, c = 32;
        for (i = 0; i < GOSD_MAXLINES; i++) {
            int j;
            for (j = 0; j < GOSD_MAXCOLS; j++) { lines[i][j] = (char) c; c = c == 95 ? 32 : c + 1; }
            lines[i][GOSD_MAXCOLS] = 0;
        }
        check_frame(lines, GOSD_MAXLINES, 1600, 1200, GOSD_POS_BR);
    }
}

TEST(the_worst_text_fits_the_rectangle_buffer)
{
    static gosd_rect_t r[GOSD_MAXRECTS];
    char lines[GOSD_MAXLINES][GOSD_MAXCOLS + 1];
    gosd_layout_t L;
    int g, worstGlyph = 0, worstN = 0, i, n;

    for (g = 0; g < 64; g++) {
        gosd_rect_t t[GOSD_GLYPH_MAXRECTS];
        n = gosd_glyph_rects(gosd_font[g], t);
        if (n > worstN) { worstN = n; worstGlyph = g; }
    }
    for (i = 0; i < GOSD_MAXLINES; i++) {
        memset(lines[i], 32 + worstGlyph, GOSD_MAXCOLS);
        lines[i][GOSD_MAXCOLS] = 0;
    }
    n = gosd_build(lines, GOSD_MAXLINES, 1600, 1200, GOSD_POS_TL, r, GOSD_MAXRECTS, &L);
    CHECK_EQ_I(n, 1 + GOSD_MAXLINES * GOSD_MAXCOLS * worstN);
    CHECK(n <= GOSD_MAXRECTS, "fits");
    /* a short buffer is never overrun */
    n = gosd_build(lines, GOSD_MAXLINES, 1600, 1200, GOSD_POS_TL, r, 10, &L);
    CHECK_EQ_I(n, 10);
    n = gosd_build(lines, GOSD_MAXLINES, 1600, 1200, GOSD_POS_TL, r, 0, &L);
    CHECK_EQ_I(n, 0);
}

TEST(lower_left_origin_mirrors_rows_onto_the_same_pixels)
{
    /* The card with SST_YORIGIN draws app row y at screen row h-1-y. The
     * overlay sends edge y as h-y; rasterised in app space and mirrored, every
     * rectangle must land on the screen rows it covers top-down. */
    static gosd_rect_t r[GOSD_MAXRECTS], f[GOSD_MAXRECTS];
    char lines[GOSD_MAXLINES][GOSD_MAXCOLS + 1];
    gosd_layout_t L;
    gosd_view_t v;
    const unsigned w = 800, h = 600;
    unsigned char *a, *b;
    int n, i, x, y, diff = 0;

    memset(&v, 0, sizeof v);
    v.valid = 1; v.fps10 = 999; v.chips = 4; v.sli = 4; v.samples = 1;
    v.width = w; v.height = h; v.bpp = 32;
    n = gosd_format(GOSD_FULL, &v, lines);
    n = gosd_build(lines, n, w, h, GOSD_POS_BL, r, GOSD_MAXRECTS, &L);
    for (i = 0; i < n; i++) {
        int y0 = gosd_hw_y(r[i].y0, h, 1), y1 = gosd_hw_y(r[i].y1, h, 1);
        f[i] = r[i];
        f[i].y0 = (short) (y0 < y1 ? y0 : y1);
        f[i].y1 = (short) (y0 < y1 ? y1 : y0);
        CHECK_EQ_I(gosd_hw_y(r[i].y0, h, 0), r[i].y0);
    }
    a = canvas_new((int) w, (int) h);
    b = canvas_new((int) w, (int) h);
    raster(a, (int) w, (int) h, r, n);
    raster(b, (int) w, (int) h, f, n);     /* b is in app space: row y = screen row h-1-y */
    for (y = 0; y < (int) h; y++)
        for (x = 0; x < (int) w; x++)
            if (a[y * w + x] != b[((int) h - 1 - y) * w + x]) diff++;
    CHECK_EQ_I(diff, 0);
    free(a);
    free(b);
}

/* ==== (c) switches, gates, hotkey ========================================= */
TEST(mode_switch_values)
{
    int k;
    CHECK_EQ_I(gosd_parse_mode(NULL, &k), GOSD_OFF); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("", &k), GOSD_OFF); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("  ", &k), GOSD_OFF); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("0", &k), GOSD_OFF); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("off", &k), GOSD_OFF); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("OFF", &k), GOSD_OFF); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("fps", &k), GOSD_FPS); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode(" Fps\t", &k), GOSD_FPS); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("1", &k), GOSD_FPS); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("full", &k), GOSD_FULL); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("FULL", &k), GOSD_FULL); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_mode("2", &k), GOSD_FULL); CHECK_EQ_I(k, 1);
    /* junk is OFF and said so */
    CHECK_EQ_I(gosd_parse_mode("yes", &k), GOSD_OFF); CHECK_EQ_I(k, 0);
    CHECK_EQ_I(gosd_parse_mode("3", &k), GOSD_OFF); CHECK_EQ_I(k, 0);
    CHECK_EQ_I(gosd_parse_mode("fpss", &k), GOSD_OFF); CHECK_EQ_I(k, 0);
    CHECK_EQ_I(gosd_parse_mode("fp", &k), GOSD_OFF); CHECK_EQ_I(k, 0);
    CHECK_EQ_I(gosd_parse_mode("f ps", &k), GOSD_OFF); CHECK_EQ_I(k, 0);
    CHECK_EQ_I(gosd_parse_mode("01", &k), GOSD_OFF); CHECK_EQ_I(k, 0);
}

TEST(key_switch_values)
{
    int k;
    CHECK_EQ_U(gosd_parse_key(NULL, &k), 0); CHECK_EQ_I(k, 1);
    CHECK_EQ_U(gosd_parse_key("", &k), 0); CHECK_EQ_I(k, 1);
    CHECK_EQ_U(gosd_parse_key("0", &k), 0); CHECK_EQ_I(k, 1);
    CHECK_EQ_U(gosd_parse_key("145", &k), 145); CHECK_EQ_I(k, 1);   /* VK_SCROLL */
    CHECK_EQ_U(gosd_parse_key("0x91", &k), 145); CHECK_EQ_I(k, 1);
    CHECK_EQ_U(gosd_parse_key("0X7a", &k), 122); CHECK_EQ_I(k, 1);  /* VK_F11 */
    CHECK_EQ_U(gosd_parse_key(" 123 ", &k), 123); CHECK_EQ_I(k, 1);
    CHECK_EQ_U(gosd_parse_key("254", &k), 254); CHECK_EQ_I(k, 1);
    CHECK_EQ_U(gosd_parse_key("255", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("-1", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("abc", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("12a", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("0x", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("0x1g", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("1 2", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("99999999999999999999", &k), 0); CHECK_EQ_I(k, 0);
    CHECK_EQ_U(gosd_parse_key("scroll", &k), 0); CHECK_EQ_I(k, 0);
}

TEST(position_switch_values)
{
    int k;
    CHECK_EQ_I(gosd_parse_pos(NULL, &k), GOSD_POS_TL); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_pos("", &k), GOSD_POS_TL); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_pos("tl", &k), GOSD_POS_TL); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_pos("TR", &k), GOSD_POS_TR); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_pos("bl", &k), GOSD_POS_BL); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_pos(" br ", &k), GOSD_POS_BR); CHECK_EQ_I(k, 1);
    CHECK_EQ_I(gosd_parse_pos("center", &k), GOSD_POS_TL); CHECK_EQ_I(k, 0);
    CHECK_EQ_I(gosd_parse_pos("t", &k), GOSD_POS_TL); CHECK_EQ_I(k, 0);
}

TEST(any_anti_aliasing_refuses_the_session)
{
    CHECK_EQ_I(gosd_session(1, 0), GOSD_SESSION_DRAW);
    CHECK_EQ_I(gosd_session(0, 0), GOSD_SESSION_DRAW);
    CHECK_EQ_I(gosd_session(2, 0), GOSD_SESSION_AA);
    CHECK_EQ_I(gosd_session(4, 0), GOSD_SESSION_AA);
    CHECK_EQ_I(gosd_session(8, 0), GOSD_SESSION_AA);
    CHECK_EQ_I(gosd_session(1, 1), GOSD_SESSION_WINDOWED);
    CHECK_EQ_I(gosd_session(4, 1), GOSD_SESSION_WINDOWED);
    CHECK(strstr(gosd_session_name(GOSD_SESSION_AA), "REFUSED") != NULL, "a refusal says so");
    CHECK(strstr(gosd_session_name(GOSD_SESSION_WINDOWED), "REFUSED") != NULL, "a refusal says so");
    CHECK(strcmp(gosd_session_name(GOSD_SESSION_DRAW), "drawn") == 0, "drawn");
}

TEST(frame_gate_order_and_the_colour_mask)
{
    const gosd_u32 all = GOSD_RM_RGB_WMASK | (1u << 20) | 2u;
    CHECK_EQ_I(gosd_frame(1, 1, 0, 0, 1, all), GOSD_FRAME_DRAW);
    CHECK_EQ_I(gosd_frame(0, 0, 1, 3, 1, 0), GOSD_FRAME_HIDDEN);       /* hidden wins */
    /* a texture-buffer frame is TEXBUF whatever toBackBuffer says: _grOsdSwap passes
     * curBuffer == backBuffer, and tbext sets curBuffer = 0xffffffff (distate.c
     * grRenderBuffer, gtex.c grTextureBuffer) - so (1, 0, 1, ...) is exactly the
     * argument tuple of a tbext frame in a double-buffered session, which 60f2a0e
     * counted as "front" (094g final review, 2026-12-16) */
    CHECK_EQ_I(gosd_frame(1, 0, 1, 3, 1, 0), GOSD_FRAME_TEXBUF);
    CHECK_EQ_I(gosd_frame(1, 0, 1, 0, 1, all), GOSD_FRAME_TEXBUF);
    CHECK_EQ_I(gosd_frame(1, 1, 1, 3, 1, 0), GOSD_FRAME_TEXBUF);
    CHECK_EQ_I(gosd_frame(1, 0, 0, 0, 1, all), GOSD_FRAME_FRONT);      /* the plain front buffer */
    CHECK_EQ_I(gosd_frame(1, 0, 0, 3, 1, 0), GOSD_FRAME_FRONT);        /* front before lfb/masked */
    CHECK_EQ_I(gosd_frame(1, 1, 0, 1, 1, 0), GOSD_FRAME_LFB);
    CHECK_EQ_I(gosd_frame(1, 1, 0, 0, 1, all & ~(1u << 18)), GOSD_FRAME_MASKED);
    CHECK_EQ_I(gosd_frame(1, 1, 0, 0, 1, (1u << 17) | (1u << 19)), GOSD_FRAME_MASKED);
    CHECK_EQ_I(gosd_frame(1, 1, 0, 0, 0, 0), GOSD_FRAME_DRAW);         /* not Napalm: no renderMode masks */
    CHECK_EQ_I(gosd_frame(1, 1, 0, 0, 1, GOSD_RM_RGB_WMASK), GOSD_FRAME_DRAW); /* alpha mask off is fine */
    CHECK(strcmp(gosd_frame_name(GOSD_FRAME_LFB), "lfb") == 0, "names");
    CHECK(strcmp(gosd_frame_name(99), "?") == 0, "names");
}

/* A model of Win32's async key state for one key: down or up, and the
 * "pressed since the last read" bit, which a key-down event sets (autorepeat
 * ones too) and ANY GetAsyncKeyState read of the key clears. ak_read returns
 * what (unsigned short) GetAsyncKeyState(vk) returns. */
typedef struct { int down, since; } akey_t;
static void ak_down(akey_t *k) { k->down = 1; k->since = 1; }
static void ak_up(akey_t *k) { k->down = 0; }
static unsigned ak_read(akey_t *k)
{
    const unsigned v = (k->down ? GOSD_KEY_DOWN : 0u) | (k->since ? GOSD_KEY_SINCE : 0u);
    k->since = 0;
    return v;
}
/* the agent's UIKEY (agent/src/input.c send_key_press_ex): keybd_event down,
 * then up, back to back - both between two swaps */
static void ak_uikey(akey_t *k) { ak_down(k); ak_up(k); }

/* 7889f81's hotkey, gosd_key_edge: GetAsyncKeyState's high bit alone. Kept
 * to show what it missed; the DLL no longer has it. */
static int old_key_edge_7889f81(int *wasDown, int downNow)
{
    const int press = downNow && !*wasDown;
    *wasDown = downNow ? 1 : 0;
    return press;
}

TEST(hotkey_raw_bits)
{
    int was;
    CHECK_EQ_U(GOSD_KEY_DOWN, 0x8000u);
    CHECK_EQ_U(GOSD_KEY_SINCE, 0x0001u);
    was = 0; CHECK_EQ_I(gosd_key_poll(&was, 0x0000u), 0); CHECK_EQ_I(was, 0);
    was = 0; CHECK_EQ_I(gosd_key_poll(&was, 0x8000u), 1); CHECK_EQ_I(was, 1);
    was = 0; CHECK_EQ_I(gosd_key_poll(&was, 0x8001u), 1); CHECK_EQ_I(was, 1);
    was = 0; CHECK_EQ_I(gosd_key_poll(&was, 0x0001u), 1); CHECK_EQ_I(was, 0);   /* down and up between */
    was = 0; CHECK_EQ_I(gosd_key_poll(&was, (unsigned short) -1), 1); CHECK_EQ_I(was, 1); /* SHORT -1 */
    was = 1; CHECK_EQ_I(gosd_key_poll(&was, 0x8001u), 0); CHECK_EQ_I(was, 1);   /* held, autorepeat */
    was = 1; CHECK_EQ_I(gosd_key_poll(&was, 0x8000u), 0); CHECK_EQ_I(was, 1);   /* held */
    was = 1; CHECK_EQ_I(gosd_key_poll(&was, 0x0001u), 0); CHECK_EQ_I(was, 0);   /* released after repeats */
    was = 1; CHECK_EQ_I(gosd_key_poll(&was, 0x0000u), 0); CHECK_EQ_I(was, 0);   /* released */
    was = 1; gosd_key_prime(&was, 0x0001u); CHECK_EQ_I(was, 0);                  /* a stale bit is dropped */
    was = 0; gosd_key_prime(&was, 0x8000u); CHECK_EQ_I(was, 1);                  /* held at the open */
    was = 0; gosd_key_prime(&was, 0x8001u); CHECK_EQ_I(was, 1);
}

TEST(hotkey_sees_a_press_and_release_between_two_swaps)
{
    akey_t k = {0, 0};
    int was = 0, toggles = 0, oldWas = 0, oldToggles = 0, i;

    /* the hardware plan's step 6: two UIKEYs, each between two swaps */
    gosd_key_prime(&was, ak_read(&k));                  /* the session open */
    for (i = 0; i < 6; i++) {
        if (i == 1 || i == 4)
            ak_uikey(&k);
        toggles += gosd_key_poll(&was, ak_read(&k));    /* one swap */
    }
    CHECK_EQ_I(toggles, 2);                             /* the totals' "2 key toggles" */

    /* 7889f81 read the same key state and saw nothing */
    k.down = k.since = 0;
    (void) ak_read(&k);
    for (i = 0; i < 6; i++) {
        if (i == 1 || i == 4)
            ak_uikey(&k);
        oldToggles += old_key_edge_7889f81(&oldWas, (ak_read(&k) & GOSD_KEY_DOWN) != 0);
    }
    CHECK_EQ_I(oldToggles, 0);

    /* a quick tap at ~10 fps (DOOM 3 on the V5): down and up inside one frame */
    k.down = k.since = 0;
    was = 0; toggles = 0;
    gosd_key_prime(&was, ak_read(&k));
    ak_down(&k); ak_up(&k);
    toggles += gosd_key_poll(&was, ak_read(&k));
    toggles += gosd_key_poll(&was, ak_read(&k));
    CHECK_EQ_I(toggles, 1);

    /* two taps in two frames: two toggles; two taps inside ONE frame are one */
    k.down = k.since = 0;
    was = 0; toggles = 0;
    ak_uikey(&k); toggles += gosd_key_poll(&was, ak_read(&k));
    ak_uikey(&k); toggles += gosd_key_poll(&was, ak_read(&k));
    ak_uikey(&k); ak_uikey(&k); toggles += gosd_key_poll(&was, ak_read(&k));
    CHECK_EQ_I(toggles, 3);
}

TEST(hotkey_a_held_key_toggles_once)
{
    akey_t k = {0, 0};
    int was = 0, toggles = 0, i;

    gosd_key_prime(&was, ak_read(&k));
    ak_down(&k);                                        /* pressed */
    toggles += gosd_key_poll(&was, ak_read(&k));
    for (i = 0; i < 20; i++) {                          /* held: autorepeat between swaps */
        ak_down(&k);
        toggles += gosd_key_poll(&was, ak_read(&k));
    }
    ak_down(&k);                                        /* a repeat, then the release, */
    ak_up(&k);                                          /* both before the next swap */
    toggles += gosd_key_poll(&was, ak_read(&k));
    toggles += gosd_key_poll(&was, ak_read(&k));
    CHECK_EQ_I(toggles, 1);
    CHECK_EQ_I(was, 0);

    /* level samples alone (the low bit always 0, as if another reader took
     * it): one toggle per press seen down, as 7889f81 counted */
    {
        static const int down[] = {0, 1, 1, 1, 0, 0, 1, 0, 1, 1, 0};
        int n = 0, o = 0, ow = 0;
        was = 0;
        for (i = 0; i < (int) (sizeof down / sizeof down[0]); i++) {
            n += gosd_key_poll(&was, down[i] ? GOSD_KEY_DOWN : 0u);
            o += old_key_edge_7889f81(&ow, down[i]);
        }
        CHECK_EQ_I(n, 3);
        CHECK_EQ_I(o, 3);
        /* the same with the low bit set at every down sample (autorepeat) */
        n = 0; was = 0;
        for (i = 0; i < (int) (sizeof down / sizeof down[0]); i++)
            n += gosd_key_poll(&was, down[i] ? GOSD_KEY_DOWN | GOSD_KEY_SINCE : 0u);
        CHECK_EQ_I(n, 3);
    }
}

TEST(hotkey_a_press_from_before_the_session_is_not_one)
{
    akey_t k = {0, 0};
    int was = 0, toggles = 0;

    /* Scroll Lock pressed at the desktop, nobody read it since: the low bit
     * is still set when the game opens Glide. The open's read drops it. */
    ak_uikey(&k);
    gosd_key_prime(&was, ak_read(&k));
    toggles += gosd_key_poll(&was, ak_read(&k));
    CHECK_EQ_I(toggles, 0);
    /* without that read the first swap would have hidden the panel */
    k.down = 0; k.since = 0;
    ak_uikey(&k);
    was = 0;
    CHECK_EQ_I(gosd_key_poll(&was, ak_read(&k)), 1);

    /* held through the open: not a press until released and pressed again */
    k.down = k.since = 0;
    was = 0; toggles = 0;
    ak_down(&k);
    gosd_key_prime(&was, ak_read(&k));
    ak_down(&k);                                        /* autorepeat */
    toggles += gosd_key_poll(&was, ak_read(&k));
    ak_up(&k);
    toggles += gosd_key_poll(&was, ak_read(&k));
    CHECK_EQ_I(toggles, 0);
    ak_down(&k);
    toggles += gosd_key_poll(&was, ak_read(&k));
    CHECK_EQ_I(toggles, 1);

    /* the low bit is shared: if the game reads the same key first, a tap
     * between two swaps is lost (the design note says so) - only a press
     * still down at a swap is seen */
    k.down = k.since = 0;
    was = 0; toggles = 0;
    ak_uikey(&k);
    (void) ak_read(&k);                                 /* the game's own GetAsyncKeyState */
    toggles += gosd_key_poll(&was, ak_read(&k));
    CHECK_EQ_I(toggles, 0);
}

/* ==== (d) the statistics window ============================================ */
TEST(statistics_window_fps_frame_times_and_counters)
{
    gosd_stats_t s;
    const gosd_u64 f = 1000000;         /* 1 MHz */
    gosd_u64 t = 5000000;
    gosd_u32 tris = 100, dl = 7, by = 1000;
    int i, pub = 0;

    gosd_stats_init(&s, f);
    CHECK_EQ_I(gosd_stats_frame(&s, t, tris, dl, by), 0);      /* the first swap starts the clock */
    CHECK_EQ_I(s.valid, 0);
    for (i = 1; i <= 48; i++) {                 /* frames of 10 ms, the 20th of 30 ms */
        t += (i == 20) ? 30000 : 10000;
        tris += 2000; dl += 1; by += 4096;
        pub += gosd_stats_frame(&s, t, tris, dl, by);
        if (i < 48) CHECK_EQ_I(pub, 0);
    }
    CHECK_EQ_I(pub, 1);                         /* 47 x 10 + 30 = 500 ms: the 48th closes it */
    CHECK_EQ_I(s.valid, 1);
    CHECK_EQ_U(s.fps10, 960);                   /* 48 frames / 0.5 s = 96.0 */
    CHECK_EQ_U(s.ms10, 104);                    /* 500 / 48 = 10.42 */
    CHECK_EQ_U(s.max10, 300);                   /* the 30 ms frame */
    CHECK_EQ_U(s.tris, 2000);
    CHECK_EQ_U(s.texdl, 1);
    CHECK_EQ_U(s.texkb, 4);
    CHECK_EQ_U(s.windows, 1);
    /* the next window starts empty */
    CHECK_EQ_U(s.frames, 0);
    CHECK_EQ_U(s.maxDt, 0);
}

TEST(statistics_at_the_acpi_timer_and_high_rates)
{
    gosd_stats_t s;
    const gosd_u64 f = 3579545;         /* the ACPI PM timer XP's QPC often uses */
    gosd_u64 t = 123456789;
    int i;

    gosd_stats_init(&s, f);
    gosd_stats_frame(&s, t, 0, 0, 0);
    for (i = 0; i < 2000 && !s.valid; i++) {     /* ~1000 fps */
        t += f / 1000;
        gosd_stats_frame(&s, t, 0, 0, 0);
    }
    CHECK(s.valid, "published");
    CHECK(s.fps10 >= 9990 && s.fps10 <= 10010, "about 1000.0 fps");
    CHECK_EQ_U(s.ms10, 10);
    /* a 20-second stall in a window: caps hold, no overflow */
    gosd_stats_frame(&s, t + 20 * f, 0, 0, 0);
    CHECK_EQ_U(s.max10, GOSD_CAP10);
    CHECK(s.fps10 <= 1, "0.1 fps or less");
}

TEST(counter_wrap_and_reset)
{
    gosd_stats_t s;
    gosd_u64 t = 0;
    int i;

    CHECK_EQ_U(gosd_delta32(10, 0xfffffff0u), 26);     /* a wrap */
    CHECK_EQ_U(gosd_delta32(5000, 1000000), 5000);     /* grResetTriStats: counted from 0 */
    CHECK_EQ_U(gosd_delta32(7, 7), 0);
    gosd_stats_init(&s, 1000);
    gosd_stats_frame(&s, t, 0xffffff00u, 0, 0);
    for (i = 1; i <= 10; i++) {
        t += 50;
        gosd_stats_frame(&s, t, 0xffffff00u + 100u * (gosd_u32) i, 0, 0);
    }
    CHECK(s.valid, "published at 500 ms");
    CHECK_EQ_U(s.tris, 100);
}

TEST(no_timer_never_publishes_and_a_timer_going_back_restarts)
{
    gosd_stats_t s;
    int i;
    gosd_stats_init(&s, 0);
    for (i = 0; i < 100; i++)
        CHECK_EQ_I(gosd_stats_frame(&s, (gosd_u64) i * 1000, 0, 0, 0), 0);
    CHECK_EQ_I(s.valid, 0);
    gosd_stats_init(&s, 1000);
    gosd_stats_frame(&s, 1000, 0, 0, 0);
    gosd_stats_frame(&s, 1200, 0, 0, 0);
    gosd_stats_frame(&s, 100, 0, 0, 0);                 /* went back: restart here */
    CHECK_EQ_U(s.frames, 0);
    CHECK_EQ_U(s.t0, 100);
    gosd_stats_frame(&s, 650, 0, 0, 0);
    CHECK_EQ_I(s.valid, 1);
    CHECK_EQ_U(s.fps10, 18);                            /* 1 frame in 550 ms */
}

/* ==== (e) text ================================================================ */
TEST(text_lines_for_each_mode)
{
    char l[GOSD_MAXLINES][GOSD_MAXCOLS + 1];
    gosd_view_t v;
    int n, i;

    memset(&v, 0, sizeof v);
    v.chips = 4; v.sli = 4; v.samples = 1; v.width = 1024; v.height = 768; v.bpp = 16;
    n = gosd_format(GOSD_FPS, &v, l);
    CHECK_EQ_I(n, 1);
    CHECK(strcmp(l[0], "FPS --.-") == 0, l[0]);
    n = gosd_format(GOSD_FULL, &v, l);
    CHECK_EQ_I(n, 6);
    CHECK(strcmp(l[0], "FPS --.-") == 0, l[0]);
    CHECK(strcmp(l[1], "MS --.- MAX --.-") == 0, l[1]);
    CHECK(strcmp(l[2], "TRI --") == 0, l[2]);
    CHECK(strcmp(l[3], "TEX --") == 0, l[3]);
    CHECK(strcmp(l[4], "CHIPS 4 SLI 4 AA 1") == 0, l[4]);
    CHECK(strcmp(l[5], "1024X768X16") == 0, l[5]);
    v.valid = 1; v.fps10 = 1479; v.ms10 = 68; v.max10 = 121; v.tris = 23456;
    v.texdl = 3; v.texkb = 12;
    n = gosd_format(GOSD_FULL, &v, l);
    CHECK(strcmp(l[0], "FPS 147.9") == 0, l[0]);
    CHECK(strcmp(l[1], "MS 6.8 MAX 12.1") == 0, l[1]);
    CHECK(strcmp(l[2], "TRI 23456") == 0, l[2]);
    CHECK(strcmp(l[3], "TEX 3 12KB") == 0, l[3]);
    v.fps10 = 5; v.ms10 = 0; v.tris = 0; v.texdl = 0; v.texkb = 0;
    gosd_format(GOSD_FULL, &v, l);
    CHECK(strcmp(l[0], "FPS 0.5") == 0, l[0]);
    CHECK(strcmp(l[1], "MS 0.0 MAX 12.1") == 0, l[1]);
    CHECK(strcmp(l[3], "TEX 0 0KB") == 0, l[3]);
    CHECK_EQ_I(gosd_format(GOSD_OFF, &v, l), 0);
    CHECK_EQ_I(gosd_format(7, &v, l), 0);
    /* the widest values stay inside 24 columns */
    v.fps10 = v.ms10 = v.max10 = GOSD_CAP10;
    v.tris = v.texdl = v.texkb = GOSD_CAPN;
    v.chips = v.sli = v.samples = 4294967295u; v.width = v.height = v.bpp = 4294967295u;
    n = gosd_format(GOSD_FULL, &v, l);
    for (i = 0; i < n; i++)
        CHECK(strlen(l[i]) <= GOSD_MAXCOLS, l[i]);
    CHECK(strcmp(l[1], "MS 9999.9 MAX 9999.9") == 0, l[1]);
    CHECK(strcmp(l[3], "TEX 9999999 9999999KB") == 0, l[3]);
}

/* ==== (f) register values ===================================================== */
TEST(the_overlay_draws_flat_blended_and_unclipped)
{
    const gosd_u32 keepFbz = GOSD_FBZ_YORIGIN | (1u << 8) /* dither */ | (1u << 11) /* 2x2 */ |
                             (1u << 19) /* dither subtract */;
    const gosd_u32 junkFbz = GOSD_FBZ_ENCHROMAKEY | GOSD_FBZ_ENSTIPPLE | GOSD_FBZ_WBUFFER |
                             GOSD_FBZ_ENDEPTHBUFFER | GOSD_FBZ_ZAWRMASK | GOSD_FBZ_ENSTIPPLEPATTERN |
                             GOSD_FBZ_ENALPHAMASK | GOSD_FBZ_ENZBIAS | GOSD_FBZ_ENALPHABUFFER |
                             GOSD_FBZ_ZCMP_ZACOLOR | GOSD_FBZ_DEPTH_FLOAT_SEL | (2u << 5);
    gosd_u32 v;

    v = gosd_fbzmode(keepFbz | junkFbz);
    CHECK_EQ_U(v & keepFbz, keepFbz);
    CHECK_EQ_U(v & (junkFbz & ~GOSD_FBZ_ZFUNC), 0);
    CHECK_EQ_U((v & GOSD_FBZ_ZFUNC) >> GOSD_FBZ_ZFUNC_SHIFT, GOSD_CMP_ALWAYS);
    CHECK(v & GOSD_FBZ_ENRECTCLIP, "clipped to the (full-screen) clip window");
    CHECK(v & GOSD_FBZ_RGBWRMASK, "colour writes on");
    CHECK_EQ_U(gosd_fbzmode(0), GOSD_FBZ_ENRECTCLIP | GOSD_FBZ_RGBWRMASK | (7u << 5));

    /* colour and alpha from c0, nothing from a texture; the column band,
     * PARMADJUST and the clamp are the game's */
    CHECK_EQ_U(gosd_fbzcolorpath(0), 0x0102413au);
    v = gosd_fbzcolorpath(0xffffffffu);
    CHECK_EQ_U(v, 0x0102413au | GOSD_FCP_PARMADJUST | GOSD_FCP_RGBAZ_CLAMP | GOSD_FCP_COLUMN_BAND);
    CHECK_EQ_U(v & GOSD_FCP_ENTEXTUREMAP, 0);
    CHECK_EQ_U(v & (1u << 29), 0);                      /* no edge antialiasing */
    CHECK_EQ_U(v & (1u << 7), 0);                       /* no texture-alpha override */

    /* blend: src alpha / 1 - src alpha on colour, the destination alpha kept */
    CHECK_EQ_U(gosd_alphamode(), 0x00405110u);
    CHECK_EQ_U(gosd_alphamode() & 1u, 0);               /* no alpha test */

    CHECK(gosd_tex_on(GOSD_FCP_ENTEXTUREMAP), "texturing seen");
    CHECK(!gosd_tex_on(~GOSD_FCP_ENTEXTUREMAP), "no texturing seen");
}

TEST(fog_stencil_and_combine_are_touched_only_when_they_must_change)
{
    gosd_u32 v;
    int b;
    /* fogMode, bit by bit, against LITERAL positions (h3defs.h): bits 0-5 (the
     * fog equation: enable, add, mult, alpha, z, constant) and 8-11 (the blend
     * operation: RGB reverse, RGB subtract, alpha reverse, alpha subtract) go;
     * bits 6-7 (fog dither, fog zones - nothing without fog) and 12 up (the
     * dither rotation) stay. A mask that loses one of the ten fails here. */
    CHECK_EQ_U(GOSD_FOG_OFF, 0xF3Fu);
    for (b = 0; b < 32; b++) {
        const gosd_u32 bit = 1u << b;
        const int goes = b <= 5 || (b >= 8 && b <= 11);
        const int touched = gosd_fogmode(bit, &v);
        if (touched != goes || v != (goes ? 0u : bit))
            fprintf(stderr, "    fogMode bit %d: touched %d value 0x%x\n", b, touched, v);
        CHECK_EQ_I(touched, goes);
        CHECK_EQ_U(v, goes ? 0u : bit);
    }
    /* each blend-operation bit alone forces the write and is cleared: a
     * subtractive or reversed blend left by the game's last draw would
     * otherwise blend the panel as 0*src - 1*dst */
    {
        static const gosd_u32 op[4] = { GOSD_FOG_RGB_BLEND_REVERSE, GOSD_FOG_RGB_BLEND_SUB,
                                        GOSD_FOG_A_BLEND_REVERSE, GOSD_FOG_A_BLEND_SUB };
        static const gosd_u32 at[4] = { 1u << 8, 1u << 9, 1u << 10, 1u << 11 };
        for (b = 0; b < 4; b++) {
            CHECK_EQ_U(op[b], at[b]);
            CHECK_EQ_I(gosd_fogmode(op[b], &v), 1);
            CHECK_EQ_U(v, 0);
            CHECK_EQ_I(gosd_fogmode(op[b] | (3u << 12), &v), 1);
            CHECK_EQ_U(v, 3u << 12);
        }
    }
    /* fog: the fog equation and the blend-operation bits go, dither rotation stays */
    CHECK_EQ_I(gosd_fogmode(0, &v), 0);
    CHECK_EQ_I(gosd_fogmode((3u << 12) | (1u << 6), &v), 0);            /* dither only */
    CHECK_EQ_I(gosd_fogmode(GOSD_FOG_ENFOGGING | (3u << 12), &v), 1);
    CHECK_EQ_U(v, 3u << 12);
    CHECK_EQ_I(gosd_fogmode(GOSD_FOG_RGB_BLEND_SUB, &v), 1);             /* a reverse-subtract blend */
    CHECK_EQ_U(v, 0);
    CHECK_EQ_I(gosd_fogmode(0xffffffffu, &v), 1);
    CHECK_EQ_U(v, ~GOSD_FOG_OFF);
    /* stencil: any non-zero mode is replaced by "disabled, write mask 0" */
    CHECK_EQ_I(gosd_stencilmode(0, &v), 0);
    CHECK_EQ_I(gosd_stencilmode(GOSD_SM_ENABLE | 0xff0000u, &v), 1);
    CHECK_EQ_U(v, 0);
    CHECK_EQ_I(gosd_stencilmode(0x00ff0000u, &v), 1);                   /* a write mask alone */
    /* combine: only the extended-combine enable goes */
    CHECK_EQ_I(gosd_combinemode(0x0000abcdu, &v), 0);
    CHECK_EQ_I(gosd_combinemode(GOSD_CM_USE_COMBINE_MODE | 0x1234u, &v), 1);
    CHECK_EQ_U(v, 0x1234u);
}

TEST(clip_words_are_glides_own_for_a_full_screen_window)
{
    gosd_u32 lr, bt, lr1, bt1;
    gosd_clip(1024, 768, &lr, &bt);
    CHECK_EQ_U(lr, 1024);                               /* left 0 << 16 | right */
    CHECK_EQ_U(bt, 768);                                /* bottom 0 << 16 | top */
    gosd_clip1(1024, 768, &lr1, &bt1);
    CHECK_EQ_U(lr1, 1024);
    CHECK_EQ_U(bt1, 768);
    gosd_clip1(1023, 767, &lr1, &bt1);                  /* widened to even edges */
    CHECK_EQ_U(lr1, 1024);
    CHECK_EQ_U(bt1, 768);
    gosd_clip(1600, 1200, &lr, &bt);
    CHECK_EQ_U(lr, 1600);
    CHECK_EQ_U(bt, 1200);
}

TEST(fifo_cost_of_a_frame)
{
    static gosd_rect_t r[GOSD_MAXRECTS];
    char l[GOSD_MAXLINES][GOSD_MAXCOLS + 1];
    gosd_layout_t L;
    gosd_view_t v;
    int nFps, nFull;
    unsigned regMin, regMax;

    memset(&v, 0, sizeof v);
    v.valid = 1; v.fps10 = 1479; v.ms10 = 68; v.max10 = 121; v.tris = 23456;
    v.texdl = 3; v.texkb = 12; v.chips = 4; v.sli = 4; v.samples = 1;
    v.width = 1024; v.height = 768; v.bpp = 16;
    nFps = gosd_build(l, gosd_format(GOSD_FPS, &v, l), 1024, 768, GOSD_POS_TL, r, GOSD_MAXRECTS, &L);
    nFull = gosd_build(l, gosd_format(GOSD_FULL, &v, l), 1024, 768, GOSD_POS_TL, r, GOSD_MAXRECTS, &L);
    regMin = gosd_reg_bytes(0, 0, 0, 0, 0);
    regMax = gosd_reg_bytes(1, 1, 1, 1, 1);
    CHECK_EQ_U(regMin, 84);
    CHECK_EQ_U(regMax, 172);
    CHECK_EQ_U(gosd_reg_bytes(0, 1, 0, 0, 0), 108);     /* the GBC default */
    CHECK_EQ_I(GOSD_RECT_BYTES, 36);
    printf("        a frame at 1024x768: fps %d rectangles = %d FIFO bytes, full %d = %d bytes "
           "(+ %u..%u bytes of register writes)\n",
           nFps, nFps * GOSD_RECT_BYTES, nFull, nFull * GOSD_RECT_BYTES, regMin, regMax);
    CHECK(nFps * GOSD_RECT_BYTES < 2500, "fps mode stays under 2.5 KB a frame");
    CHECK(nFull * GOSD_RECT_BYTES < 16000, "full mode stays under 16 KB a frame");
}

TEST(colours)
{
    CHECK_EQ_U(GOSD_TEXT_ARGB >> 24, 0xff);             /* the text is opaque */
    CHECK(GOSD_PANEL_ARGB >> 24 > 0x40 && GOSD_PANEL_ARGB >> 24 < 0xe0, "the panel is translucent");
    CHECK_EQ_U(GOSD_PANEL_ARGB & 0xffffff, 0);          /* black */
}

/* ==== (g) capability markers ================================================== */
static int cap_chars_ok(const char *s)
{
    for (; *s; s++)
        if (!((*s >= 'A' && *s <= 'Z') || (*s >= 'a' && *s <= 'z') || (*s >= '0' && *s <= '9') ||
              strchr("_.:=*+-", *s)))
            return 0;
    return 1;
}

/* the markers of gcaps.h's blob, in order: from r3dfx_caps_blob + 1 to the
 * empty string. Returns the count (at most max). */
static int caps_walk(const char **out, int max)
{
    const char *m = r3dfx_caps_blob + 1;
    int n = 0;
    while (*m && n < max) {
        out[n++] = m;
        m += strlen(m) + 1;
    }
    return n;
}

/* every marker this build must declare, spelled out here (not read from the
 * blob), in the blob's order */
static const char *const want_caps[] = {
    "RETRO3DFX_CAPS 1",
    "RETRO3DFX_CAP:FX_GLIDE_OSD=0", "RETRO3DFX_CAP:FX_GLIDE_OSD=fps",
    "RETRO3DFX_CAP:FX_GLIDE_OSD=full", "RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*", "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl", "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr",
    "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl", "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br",
    "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl",
};
#define NWANT ((int) (sizeof want_caps / sizeof want_caps[0]))

TEST(capability_markers_are_well_formed_and_parse)
{
    const char *list[64];
    const int nlist = caps_walk(list, 64);
    int i, caps = 0, defaults = 0, haveMode = 0, haveKey = 0, havePos = 0, others = 0;
    CHECK(nlist > 0 && strcmp(list[0], "RETRO3DFX_CAPS 1") == 0, "format line first");
    for (i = 1; i < nlist; i++) {
        const char *m = list[i], *var, *eq;
        char name[64], val[64];
        int isDef = 0, k;
        size_t nlen;

        if (strncmp(m, "RETRO3DFX_CAP:", 14) == 0) var = m + 14;
        else if (strncmp(m, "RETRO3DFX_DEFAULT:", 18) == 0) { var = m + 18; isDef = 1; }
        else { CHECK(0, m); continue; }
        CHECK(cap_chars_ok(m), m);
        eq = strchr(var, '=');
        CHECK(eq != NULL && eq[1] != 0, "ends in =value");
        if (!eq) continue;
        nlen = (size_t) (eq - var);
        CHECK(nlen > 0 && nlen < sizeof name, m);
        memcpy(name, var, nlen); name[nlen] = 0;
        snprintf(val, sizeof val, "%s", eq + 1);
        if (isDef) defaults++; else caps++;
        if (strcmp(name, "FX_GLIDE_OSD") == 0) {
            const int mode = gosd_parse_mode(val, &k);
            CHECK(k, m);
            if (isDef) { int k2; CHECK_EQ_I(mode, gosd_parse_mode(NULL, &k2)); haveMode = 1; }
        } else if (strcmp(name, "FX_GLIDE_OSD_KEY") == 0) {
            if (strcmp(val, "*") != 0) {
                const unsigned key = gosd_parse_key(val, &k);
                CHECK(k, m);
                if (isDef) { int k2; CHECK_EQ_U(key, gosd_parse_key(NULL, &k2)); haveKey = 1; }
            } else {
                CHECK(!isDef, "a default is a value");
            }
        } else if (strcmp(name, "FX_GLIDE_OSD_POS") == 0) {
            const int pos = gosd_parse_pos(val, &k);
            CHECK(k, m);
            if (isDef) { int k2; CHECK_EQ_I(pos, gosd_parse_pos(NULL, &k2)); havePos = 1; }
        } else if (strncmp(name, "FX_GLIDE_AA_", 12) == 0 || strcmp(name, "FX_GLIDE_AA8_ROOKS") == 0) {
            /* the AA resolve filters' group of the 094g build's one table: parsed
             * with h5aafilter.h by native/test_h5_glide_094g.c */
            others++;
        } else {
            fprintf(stderr, "    marker for a variable this test does not know: %s\n", m);
            CHECK(0, "every marker's parser is checked here");
        }
    }
    CHECK(haveMode && haveKey && havePos, "every variable declares its default");
    /* the overlay's twelve, in order, right at the start (the header and the
     * overlay's group): all three modes, all four corners, the defaults; then
     * only other tracks' markers (none on the standalone branch) */
    CHECK_EQ_I(nlist, NWANT + others);
    for (i = 0; i < NWANT && i < nlist; i++)
        CHECK(strcmp(list[i], want_caps[i]) == 0, want_caps[i]);
    for (i = 1; i < nlist; i++)
        if (strcmp(list[i], "RETRO3DFX_CAPS 1") == 0)
            CHECK(0, "one header for the whole table");
    printf("        %d CAP and %d DEFAULT markers (%d of them other tracks')\n", caps, defaults, others);
}

/* ---- the panel's scanner over the blob ---------------------------------------
 * ctl_caps_collect (ctl_logic.h) collects RETROGL_ markers. Renaming every
 * "RETRO3DFX_" to "RETROGL_" (two bytes shorter) keeps every byte around a
 * marker - the byte before it, its characters, the NUL after it - so the
 * scanner's verdict on a renamed marker is its verdict on the original under
 * the RETRO3DFX_ prefixes (its 96-character limit moves by 2; these are under
 * 40). */
static size_t r3_rename(const char *in, size_t n, char *out)
{
    size_t i = 0, o = 0;
    while (i < n) {
        if (n - i >= 10 && memcmp(in + i, "RETRO3DFX_", 10) == 0) {
            memcpy(out + o, "RETROGL_", 8);
            o += 8;
            i += 10;
        } else {
            out[o++] = in[i++];
        }
    }
    return o;
}

/* how many of want_caps the scanner collects from img (and the scanner's own count) */
static int r3_collect(const char *img, size_t n, int *collected, char *missing, size_t mlen)
{
    static char ren[16384], list[CTL_CAPS_MAX];
    char probe[128];
    size_t rn;
    int i, found = 0;

    missing[0] = 0;
    if (n > sizeof ren) return -1;
    rn = r3_rename(img, n, ren);
    *collected = ctl_caps_collect(ren, (unsigned long) rn, list, sizeof list);
    for (i = 0; i < NWANT; i++) {
        r3_rename(want_caps[i], strlen(want_caps[i]) + 1, probe);
        if (ctl_caps_has(list, probe))
            found++;
        else if (!missing[0])
            snprintf(missing, mlen, "%s", want_caps[i]);
    }
    return found;
}

TEST(the_panel_collects_every_marker_wherever_the_linker_puts_the_blob)
{
    /* what can sit before the blob: nothing, a NUL, text, and the two 7889f81
     * builds' real bytes - a pointer table whose last byte is the image base's
     * high byte (C variant d0 2d 71 62 d4 2d 71 62, asm variant "PnqbTnqb") */
    static const char *const before[] = {
        "", "\x00", "caps", "\xd0\x2d\x71\x62\xd4\x2d\x71\x62", "PnqbTnqb", "\x9cmqb<nqbCnqbInqbPnqbTnqb"
    };
    static const char *const after[] = { "", "tail", "\xff\xff" };
    static char img[4096];
    const size_t blobLen = sizeof r3dfx_caps_blob;      /* the literal's own NUL included */
    const char *all[64];
    const int nall = caps_walk(all, 64);                /* every marker of the table */
    int b, a;

    CHECK_EQ_U(r3dfx_caps_blob[0], 0);                  /* starts with a NUL */
    CHECK_EQ_U(r3dfx_caps_blob[blobLen - 1], 0);        /* ends in two */
    CHECK_EQ_U(r3dfx_caps_blob[blobLen - 2], 0);
    for (b = 1; b + 2 < (int) blobLen; b++)            /* no empty marker inside */
        if (r3dfx_caps_blob[b] == 0 && r3dfx_caps_blob[b + 1] == 0)
            CHECK(0, "two NULs before the end: an empty marker would end the walk early");
    for (b = 0; b < (int) (sizeof before / sizeof before[0]); b++)
        for (a = 0; a < (int) (sizeof after / sizeof after[0]); a++) {
            const size_t nb = (b == 1) ? 1 : strlen(before[b]);
            size_t n = 0;
            int got, collected;
            char missing[96];
            memcpy(img + n, "MZ\x90\0", 4); n += 4;
            memcpy(img + n, before[b], nb); n += nb;
            memcpy(img + n, r3dfx_caps_blob, blobLen); n += blobLen;
            memcpy(img + n, after[a], strlen(after[a])); n += strlen(after[a]);
            got = r3_collect(img, n, &collected, missing, sizeof missing);
            if (got != NWANT)
                fprintf(stderr, "    before #%d after #%d: %d of %d, missing %s\n", b, a, got, NWANT, missing);
            CHECK_EQ_I(got, NWANT);
            CHECK_EQ_I(collected, nall);                /* and every other track's too */
        }
}

TEST(the_panel_missed_one_marker_in_7889f81s_layout)
{
    /* 7889f81 had an array of separate literals; the linker put
     * "...FX_GLIDE_OSD=0" right after gosd_frame_name's pointer table and the
     * others after NUL padding. With pointers whose bytes are all text - as
     * the last four of the asm build's six were ("CnqbInqbPnqbTnqb") - no
     * panel scanner can tell the marker from the tail of a longer string:
     * 2.3.0's needs a NUL right before it, and 2.4.0's (branch
     * worktree-panel24), which also accepts binary data before it, finds only
     * text back to a NUL. The same scanner, the same check as above: one
     * marker short - so that check bites. */
    static char img[2048];
    size_t n = 0;
    int i, got, collected;
    char missing[96];
    memcpy(img + n, "MZ\x90\0", 4); n += 4;
    memcpy(img + n, "RETRO3DFX_CAPS 1\0\0\0\0", 20); n += 20;
    memcpy(img + n, "masked\0\0CnqbInqbPnqbTnqb", 24); n += 24;
    for (i = 1; i < NWANT; i++) {
        const size_t len = strlen(want_caps[i]) + 1;
        memcpy(img + n, want_caps[i], len); n += len;
        while (n % 4) img[n++] = 0;
    }
    got = r3_collect(img, n, &collected, missing, sizeof missing);
    CHECK_EQ_I(got, NWANT - 1);
    CHECK(strcmp(missing, "RETRO3DFX_CAP:FX_GLIDE_OSD=0") == 0, missing);
}

MUNIT_MAIN("h5 Glide FX_GLIDE_OSD on-screen statistics (" GOSD_FROM "; " GCAPS_FROM ")", {
    RUN(every_glyph_is_covered_exactly_once_by_both_covers);
    RUN(random_bitmaps_are_covered_exactly_once);
    RUN(font_is_upper_case_and_distinct);
    RUN(scale_follows_the_screen_height);
    RUN(layout_puts_the_panel_in_each_corner);
    RUN(layout_cuts_what_does_not_fit_and_refuses_nothing_fitting);
    RUN(a_frame_draws_exactly_its_text_in_every_corner_and_scale);
    RUN(the_worst_text_fits_the_rectangle_buffer);
    RUN(lower_left_origin_mirrors_rows_onto_the_same_pixels);
    RUN(mode_switch_values);
    RUN(key_switch_values);
    RUN(position_switch_values);
    RUN(any_anti_aliasing_refuses_the_session);
    RUN(frame_gate_order_and_the_colour_mask);
    RUN(hotkey_raw_bits);
    RUN(hotkey_sees_a_press_and_release_between_two_swaps);
    RUN(hotkey_a_held_key_toggles_once);
    RUN(hotkey_a_press_from_before_the_session_is_not_one);
    RUN(statistics_window_fps_frame_times_and_counters);
    RUN(statistics_at_the_acpi_timer_and_high_rates);
    RUN(counter_wrap_and_reset);
    RUN(no_timer_never_publishes_and_a_timer_going_back_restarts);
    RUN(text_lines_for_each_mode);
    RUN(the_overlay_draws_flat_blended_and_unclipped);
    RUN(fog_stencil_and_combine_are_touched_only_when_they_must_change);
    RUN(clip_words_are_glides_own_for_a_full_screen_window);
    RUN(fifo_cost_of_a_frame);
    RUN(colours);
    RUN(capability_markers_are_well_formed_and_parse);
    RUN(the_panel_collects_every_marker_wherever_the_linker_puts_the_blob);
    RUN(the_panel_missed_one_marker_in_7889f81s_layout);
})
