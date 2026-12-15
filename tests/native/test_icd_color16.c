/* test_icd_color16.c
 *
 * Guards voodoo-cleanroom ICD 0.1.90's RETROGL_COLOR16 (fork retro3dfx-gl,
 * branch retro3dfx-090: src/mesa/drivers/glide/fxcolor16.h, decided in
 * fxwgl.c wglChoosePixelFormat, read by fxsetup.c fxColor16Switch).
 *
 * The defect it answers: Quake II's ref_gl asks every ICD for one fixed pixel
 * format - 24-bit colour, 32-bit Z, dwFlags 0x25 - and `gl_bitdepth 16` only
 * sets the DISPLAY to 16 bpp (ChangeDisplaySettings) before that request.
 * wglChoosePixelFormat has always remapped a 24/32-bit request to 32-bit on a
 * Voodoo4/5 without looking at the display, so every Quake II "16-bit" row on
 * this ICD rendered ARGB8888 with a 24-bit Z (`GL PFD: color(32-bits)
 * Z(24-bit)`; Quake II 1024x768 on .124: x16 174.0 fps, x32 173.8). A period
 * ICD's formats followed the display, so the published 16-bit rows were
 * RGB565 with a 16-bit Z.
 *
 *   RETROGL_COLOR16 unset / "0" / anything but "1"   0.1.89 exactly;
 *   RETROGL_COLOR16=1   on a Voodoo4/5 a 24/32-bit request is matched as a
 *                       16-bit one when the display is 16 bpp or less, which
 *                       the unchanged depth rule turns into a 16-bit Z and the
 *                       matcher into format #2 (RGB565) -> GR_PIXFMT_RGB_565 /
 *                       GR_PIXFMT_AA_n_RGB_565.
 *
 * TRUE SOURCE when this checkout's fork clone (voodoo-cleanroom/build/
 * retro3dfx-gl) carries fxcolor16.h, else the pinned byte-identical copy
 * fxcolor16_pin.h. tests/python/test_icd_color16_source.py keeps the two
 * equal and checks, against the fork's own source: the PIX[] model below
 * (fxwgl.c pix[]), the matcher conditions (fxwgl.c wglChoosePixelFormat), the
 * depth rule, the colour-depth -> Glide pixel format map (fxapi.c
 * fxMesaCreateContext), ref_0189_color_bits() (fork commit 676acf3, 0.1.89)
 * and the call site (the display is read only when fxc16_needs_display()).
 *
 * Pinned here:
 *   - the switch: on only for "1" (blanks ignored); every other value off;
 *   - OFF (and -1, "not read yet") is 0.1.89's remap for EVERY request x
 *     board x display depth, and never asks for the display;
 *   - ON changes exactly one thing: a Voodoo4/5 24/32-bit request on a display
 *     of 1..16 bpp goes from 32 to 16 - "32-bit requests are unchanged" on a
 *     display over 16 bpp or one Windows cannot report;
 *   - end to end through a model of the matcher: Quake II's request lands on
 *     #6 (ARGB8888, Z24, S8) off and on a 32-bpp display, on #2 (RGB565, Z16)
 *     on with a 16-bpp display, and opens the board RGB_565 / AA_n_RGB_565;
 *     a 16-bit request (Quake III's r_colorbits 16) is #2 in every mode.
 */
#include "munit.h"
#include <string.h>

#if defined(__has_include)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcolor16.h")
#    include "../../voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxcolor16.h"
#    define FXC16_FROM "true source: voodoo-cleanroom/build/retro3dfx-gl fxcolor16.h"
#  endif
#endif
#ifndef FXCOLOR16_H
#  include "fxcolor16_pin.h"
#  define FXC16_FROM "pinned copy: tests/native/fxcolor16_pin.h"
#endif

/* wingdi.h PFD_* flags the matcher reads (the python test checks the values
 * against the fork's own use and mingw's wingdi.h) */
#define PFD_DOUBLEBUFFER          0x00000001u
#define PFD_STEREO                0x00000002u
#define PFD_DRAW_TO_WINDOW        0x00000004u
#define PFD_DRAW_TO_BITMAP        0x00000008u
#define PFD_SUPPORT_GDI           0x00000010u
#define PFD_SUPPORT_OPENGL        0x00000020u
#define PFD_SWAP_COPY             0x00000400u
#define PFD_DOUBLEBUFFER_DONTCARE 0x40000000u
#define PFD_STEREO_DONTCARE       0x80000000u
#define PFD_TYPE_RGBA             0
#define PFD_TYPE_COLORINDEX       1

/* fxwgl.c pix[]: the PFD fields the matcher reads and the mesaAttr each
 * format hands fxMesaCreateContext (FXMESA_COLORDEPTH / _DEPTH_SIZE /
 * _STENCIL_SIZE / _ALPHA_SIZE). The python test parses the fork's table. */
typedef struct {
    int color, alpha, depth, stencil;
    unsigned int flags;
    int mesa_color, mesa_alpha, mesa_depth, mesa_stencil;
} pixfmt;
#define W_O   (PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL)
#define W_O_D (PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER | PFD_SWAP_COPY)
static const pixfmt PIX[6] = {
    { 16, 0, 16, 0, W_O,   16, 0, 16, 0 },   /* #1 RGB565 single   */
    { 16, 0, 16, 0, W_O_D, 16, 0, 16, 0 },   /* #2 RGB565 double   */
    { 16, 1, 16, 0, W_O,   15, 1, 16, 0 },   /* #3 ARGB1555 single */
    { 16, 1, 16, 0, W_O_D, 15, 1, 16, 0 },   /* #4 ARGB1555 double */
    { 32, 8, 24, 8, W_O,   32, 8, 24, 8 },   /* #5 ARGB8888 single */
    { 32, 8, 24, 8, W_O_D, 32, 8, 24, 8 },   /* #6 ARGB8888 double */
};

/* fxwgl.c pfd_tablen(): a Voodoo4/5 offers all six, anything older the
 * first four */
static int tablen(int napalm) { return napalm ? 6 : 4; }

/* ICD 0.1.89 fxwgl.c wglChoosePixelFormat, the remap 0.1.90 replaced, as it
 * read at fork commit 676acf3 (the python test compares it):
 *   if ((pfd.cColorBits == 24) || (pfd.cColorBits == 32)) {
 *      pfd.cColorBits = (fxMesaSelectCurrentBoard(0) >= GR_SSTTYPE_Voodoo4) ? 32 : 16;
 *   }                                                                       */
static int ref_0189_color_bits(int req, int napalm)
{
    if ((req == 24) || (req == 32))
        req = napalm ? 32 : 16;
    return req;
}

/* fxwgl.c wglChoosePixelFormat, right after the remap, unchanged by 0.1.90 */
static int depth_rule(int color, int req_depth)
{
    if (color == 32)
        return 24;
    else if (color == 16)
        return 16;
    return req_depth;
}

typedef struct {
    int color, depth, alpha, stencil;
    unsigned int flags;
    int pixel_type;
} request;

/* the 0.1.90 call site: the display is read only when fxc16_needs_display();
 * the bpp handed in is what rgl_display_bpp() would answer. *asked = 1 when
 * the display would have been read */
static int remap_0190(int req, int napalm, int on, int bpp, int *asked)
{
    const int judge = fxc16_needs_display(req, napalm, on);
    if (asked)
        *asked = judge;
    if ((req == 24) || (req == 32))
        return fxc16_color_bits(req, napalm, on, judge ? bpp : 0);
    return req;
}

/* fxwgl.c wglChoosePixelFormat's loop: the first format that fits, 1-based;
 * -1 = no match */
static int match(int color, int depth, const request *r, int napalm)
{
    int i;
    for (i = 0; i < tablen(napalm); i++) {
        if (color > 0 && PIX[i].color != color)
            continue;
        if ((r->flags & PFD_DRAW_TO_WINDOW) && !(PIX[i].flags & PFD_DRAW_TO_WINDOW)) continue;
        if ((r->flags & PFD_DRAW_TO_BITMAP) && !(PIX[i].flags & PFD_DRAW_TO_BITMAP)) continue;
        if ((r->flags & PFD_SUPPORT_GDI) && !(PIX[i].flags & PFD_SUPPORT_GDI)) continue;
        if ((r->flags & PFD_SUPPORT_OPENGL) && !(PIX[i].flags & PFD_SUPPORT_OPENGL)) continue;
        if (!(r->flags & PFD_DOUBLEBUFFER_DONTCARE)
            && ((r->flags & PFD_DOUBLEBUFFER) != (PIX[i].flags & PFD_DOUBLEBUFFER))) continue;
        if (!(r->flags & PFD_STEREO_DONTCARE)
            && ((r->flags & PFD_STEREO) != (PIX[i].flags & PFD_STEREO))) continue;
        if (depth > 0 && PIX[i].depth == 0)
            continue;
        if (r->alpha > 0 && PIX[i].alpha == 0)
            continue;
        if (r->pixel_type == PFD_TYPE_RGBA)
            return i + 1;
    }
    return -1;
}

static int choose_0190(const request *r, int napalm, int on, int bpp, int *asked)
{
    const int c = remap_0190(r->color, napalm, on, bpp, asked);
    return match(c, depth_rule(c, r->depth), r, napalm);
}

static int choose_0189(const request *r, int napalm)
{
    const int c = ref_0189_color_bits(r->color, napalm);
    return match(c, depth_rule(c, r->depth), r, napalm);
}

/* fxapi.c fxMesaCreateContext: colour depth (the format's FXMESA_COLORDEPTH)
 * x fsaa (SSTH3_SLI_AA_CONFIGURATION x chips) -> the Glide pixel format the
 * board is opened with (grSstWinOpenExt); the python test parses the switch */
static const char *glide_pixfmt(int col, int fsaa)
{
    switch (col) {
    case 15:
        return fsaa == 8 ? "GR_PIXFMT_AA_8_ARGB_1555" : fsaa == 4 ? "GR_PIXFMT_AA_4_ARGB_1555"
             : fsaa == 2 ? "GR_PIXFMT_AA_2_ARGB_1555" : "GR_PIXFMT_ARGB_1555";
    case 16:
        return fsaa == 8 ? "GR_PIXFMT_AA_8_RGB_565" : fsaa == 4 ? "GR_PIXFMT_AA_4_RGB_565"
             : fsaa == 2 ? "GR_PIXFMT_AA_2_RGB_565" : "GR_PIXFMT_RGB_565";
    case 24:
    case 32:
        return fsaa == 8 ? "GR_PIXFMT_AA_8_ARGB_8888" : fsaa == 4 ? "GR_PIXFMT_AA_4_ARGB_8888"
             : fsaa == 2 ? "GR_PIXFMT_AA_2_ARGB_8888" : "GR_PIXFMT_ARGB_8888";
    }
    return "unsupported";
}

/* display depths worth sweeping: unknown (0), garbage, the 16-bit band's
 * edges, the usual modes */
static const int BPPS[] = { -1, 0, 1, 4, 8, 15, 16, 17, 24, 32, 64, 255, 65536 };
#define NBPPS ((int) (sizeof BPPS / sizeof BPPS[0]))

/* Quake II's request (ref_gl 3.20 GLimp_InitGL; dwFlags 0x25) */
static const request Q2 = { 24, 32, 0, 0, PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER,
                            PFD_TYPE_RGBA };

TEST(header_under_test)
{
    printf("    (fxcolor16.h from the %s)\n", FXC16_FROM);
    CHECK(FXC16_OFF == 0 && FXC16_ON == 1, "switch values");
    CHECK_EQ_U(Q2.flags, 0x25u);
}

TEST(the_switch_is_on_only_for_1)
{
    static const struct { const char *e; int on, known; } t[] = {
        { NULL, FXC16_OFF, 1 }, { "", FXC16_OFF, 1 }, { "   ", FXC16_OFF, 1 }, { "\t", FXC16_OFF, 1 },
        { "0", FXC16_OFF, 1 }, { " 0", FXC16_OFF, 1 }, { "0 ", FXC16_OFF, 1 }, { "\t0\t", FXC16_OFF, 1 },
        { "1", FXC16_ON, 1 }, { " 1", FXC16_ON, 1 }, { "1 ", FXC16_ON, 1 }, { "\t1\t", FXC16_ON, 1 },
        { "  1  ", FXC16_ON, 1 },
        /* not understood: OFF - an opt-in switch never turns on by accident -
         * and the log says the value was not understood */
        { "2", FXC16_OFF, 0 }, { "01", FXC16_OFF, 0 }, { "10", FXC16_OFF, 0 }, { "11", FXC16_OFF, 0 },
        { "1 1", FXC16_OFF, 0 }, { "16", FXC16_OFF, 0 }, { "on", FXC16_OFF, 0 }, { "ON", FXC16_OFF, 0 },
        { "yes", FXC16_OFF, 0 }, { "true", FXC16_OFF, 0 }, { "-1", FXC16_OFF, 0 }, { "1.0", FXC16_OFF, 0 },
        { "x1", FXC16_OFF, 0 }, { "1x", FXC16_OFF, 0 }, { "off", FXC16_OFF, 0 }, { "00", FXC16_OFF, 0 },
        { "\n1", FXC16_OFF, 0 }, { "1\r", FXC16_OFF, 0 },
    };
    int i;
    for (i = 0; i < (int) (sizeof t / sizeof t[0]); i++) {
        int known = 7;
        const int on = fxc16_switch(t[i].e, &known);
        if (on != t[i].on || known != t[i].known) {
            munit_fails++;
            fprintf(stderr, "    FAIL value \"%s\": on %d known %d, want %d %d\n",
                    t[i].e ? t[i].e : "(unset)", on, known, t[i].on, t[i].known);
        }
        CHECK_EQ_I(fxc16_switch(t[i].e, NULL), t[i].on);   /* known is optional */
    }
}

TEST(off_is_the_0189_remap_for_every_request_board_and_display)
{
    /* off (0) and "not read yet" (-1): the 0.1.89 answer, and the display is
     * never asked for - the off path makes no EnumDisplaySettings call */
    int bad = 0, req, napalm, on, b;
    for (on = -1; on <= 0; on++)
        for (napalm = 0; napalm <= 1; napalm++)
            for (req = 0; req <= 255; req++) {
                if (fxc16_needs_display(req, napalm, on))
                    bad++;
                for (b = 0; b < NBPPS; b++) {
                    int asked = 7;
                    const int got = remap_0190(req, napalm, on, BPPS[b], &asked);
                    if (got != ref_0189_color_bits(req, napalm) || asked != 0) {
                        if (bad++ < 8)
                            fprintf(stderr, "    FAIL off: req %d napalm %d on %d bpp %d -> %d "
                                    "(asked %d), 0.1.89 %d\n", req, napalm, on, BPPS[b], got,
                                    asked, ref_0189_color_bits(req, napalm));
                    }
                    if (fxc16_color_bits(req, napalm, on, BPPS[b]) != ref_0189_color_bits(req, napalm))
                        bad++;
                }
            }
    CHECK_EQ_I(bad, 0);
}

TEST(on_moves_only_a_voodoo45_24_32_bit_request_on_a_16bpp_display)
{
    int bad = 0, moved = 0, req, napalm, b;
    for (napalm = 0; napalm <= 1; napalm++)
        for (req = 0; req <= 255; req++)
            for (b = 0; b < NBPPS; b++) {
                const int bpp = BPPS[b];
                int asked = 7;
                const int got = remap_0190(req, napalm, FXC16_ON, bpp, &asked);
                const int old = ref_0189_color_bits(req, napalm);
                const int want_asked = napalm && (req == 24 || req == 32);
                const int want = (want_asked && bpp >= 1 && bpp <= 16) ? 16 : old;
                if (got != want || asked != want_asked) {
                    if (bad++ < 8)
                        fprintf(stderr, "    FAIL on: req %d napalm %d bpp %d -> %d (asked %d), "
                                "want %d (asked %d)\n", req, napalm, bpp, got, asked, want,
                                want_asked);
                }
                if (got != old) {
                    moved++;
                    /* the only move: 32 -> 16 */
                    CHECK(old == 32 && got == 16, "on moves 32 -> 16 only");
                }
            }
    CHECK_EQ_I(bad, 0);
    /* 2 requests (24, 32) x the five bpp values in 1..16 (1, 4, 8, 15, 16) */
    CHECK_EQ_I(moved, 2 * 5);
}

TEST(on_leaves_32bit_alone_on_a_display_over_16bpp_or_an_unknown_one)
{
    /* "32-bit requests are unchanged": Quake II's gl_bitdepth 32 row sets a
     * 32-bpp display and must stay ARGB8888 with the switch on */
    static const int over[] = { -1, 0, 17, 24, 32, 64, 255, 65536 };
    int i, req, napalm;
    for (i = 0; i < (int) (sizeof over / sizeof over[0]); i++)
        for (napalm = 0; napalm <= 1; napalm++)
            for (req = 0; req <= 255; req++)
                CHECK_EQ_I(fxc16_color_bits(req, napalm, FXC16_ON, over[i]),
                           ref_0189_color_bits(req, napalm));
    CHECK_EQ_I(fxc16_display_16(0), 0);
    CHECK_EQ_I(fxc16_display_16(16), 1);
    CHECK_EQ_I(fxc16_display_16(17), 0);
}

TEST(when_the_display_is_not_read_its_value_cannot_matter)
{
    /* the call site hands 0 for an unread display: prove the answer does not
     * depend on the bpp whenever fxc16_needs_display() is false */
    int bad = 0, req, napalm, on, b;
    for (on = -1; on <= 1; on++)
        for (napalm = 0; napalm <= 1; napalm++)
            for (req = 0; req <= 255; req++) {
                if (fxc16_needs_display(req, napalm, on))
                    continue;
                for (b = 0; b < NBPPS; b++)
                    if (fxc16_color_bits(req, napalm, on, BPPS[b]) != fxc16_color_bits(req, napalm, on, 0))
                        bad++;
            }
    CHECK_EQ_I(bad, 0);
    CHECK_EQ_I(fxc16_needs_display(24, 1, 1), 1);
    CHECK_EQ_I(fxc16_needs_display(32, 1, 1), 1);
    CHECK_EQ_I(fxc16_needs_display(16, 1, 1), 0);
    CHECK_EQ_I(fxc16_needs_display(24, 0, 1), 0);
    CHECK_EQ_I(fxc16_needs_display(24, 1, 0), 0);
    CHECK_EQ_I(fxc16_needs_display(24, 1, -1), 0);
}

TEST(quake2s_request_opens_rgb565_only_with_the_switch_on_a_16bpp_display)
{
    static const int fsaa[] = { 1, 2, 4, 8 };
    int asked, i, n;

    /* 0.1.89 and the switch off: #6, ARGB8888 + Z24 + S8, on any display */
    CHECK_EQ_I(choose_0189(&Q2, 1), 6);
    for (i = 0; i < NBPPS; i++) {
        CHECK_EQ_I(choose_0190(&Q2, 1, FXC16_OFF, BPPS[i], &asked), 6);
        CHECK_EQ_I(asked, 0);
    }
    /* on, with gl_bitdepth 16's display: #2, RGB565 + Z16, no stencil */
    n = choose_0190(&Q2, 1, FXC16_ON, 16, &asked);
    CHECK_EQ_I(n, 2);
    CHECK_EQ_I(asked, 1);
    CHECK_EQ_I(PIX[n - 1].mesa_color, 16);
    CHECK_EQ_I(PIX[n - 1].mesa_depth, 16);
    CHECK_EQ_I(PIX[n - 1].mesa_stencil, 0);
    CHECK_EQ_I(PIX[n - 1].depth, 16);          /* Quake II logs "Z(16-bit)" */
    CHECK_EQ_I(PIX[n - 1].color, 16);          /* ... and "color(16-bits)" */
    for (i = 0; i < 4; i++) {
        char want[40];
        if (fsaa[i] == 1)
            snprintf(want, sizeof want, "GR_PIXFMT_RGB_565");
        else
            snprintf(want, sizeof want, "GR_PIXFMT_AA_%d_RGB_565", fsaa[i]);
        CHECK(strcmp(glide_pixfmt(PIX[n - 1].mesa_color, fsaa[i]), want) == 0, want);
        CHECK(strstr(glide_pixfmt(PIX[6 - 1].mesa_color, fsaa[i]), "ARGB_8888") != NULL,
              "off: every AA level opens ARGB8888");
    }
    /* on, with gl_bitdepth 32's display, or a display Windows cannot report:
     * #6 as before */
    CHECK_EQ_I(choose_0190(&Q2, 1, FXC16_ON, 32, &asked), 6);
    CHECK_EQ_I(choose_0190(&Q2, 1, FXC16_ON, 24, &asked), 6);
    CHECK_EQ_I(choose_0190(&Q2, 1, FXC16_ON, 0, &asked), 6);
    /* a 15-bpp (555) display counts as 16-bit */
    CHECK_EQ_I(choose_0190(&Q2, 1, FXC16_ON, 15, &asked), 2);
    /* a Voodoo3 was always 16-bit: #2 whatever the switch */
    CHECK_EQ_I(choose_0189(&Q2, 0), 2);
    CHECK_EQ_I(choose_0190(&Q2, 0, FXC16_ON, 32, &asked), 2);
    CHECK_EQ_I(choose_0190(&Q2, 0, FXC16_OFF, 16, &asked), 2);
}

TEST(a_16bit_request_is_matched_as_asked_in_every_mode)
{
    /* Quake III's r_colorbits 16 / r_depthbits 16 - already RGB565 + Z16 */
    const request q3 = { 16, 16, 0, 0, PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER,
                         PFD_TYPE_RGBA };
    int on, b, napalm, asked;
    for (on = -1; on <= 1; on++)
        for (napalm = 0; napalm <= 1; napalm++)
            for (b = 0; b < NBPPS; b++) {
                CHECK_EQ_I(choose_0190(&q3, napalm, on, BPPS[b], &asked), 2);
                CHECK_EQ_I(asked, 0);
            }
}

TEST(alpha_stencil_and_single_buffer_requests_land_where_the_table_says)
{
    /* SDL/GLFW default: 32-bit colour + 8 destination alpha + stencil */
    const request sdl = { 32, 24, 8, 8, PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER,
                          PFD_TYPE_RGBA };
    request single = Q2;
    int asked, n;

    CHECK_EQ_I(choose_0190(&sdl, 1, FXC16_OFF, 16, &asked), 6);
    /* on a 16-bpp display: the 16-bit table's only alpha format, ARGB1555,
     * and no stencil - both visible in the format the game is described */
    n = choose_0190(&sdl, 1, FXC16_ON, 16, &asked);
    CHECK_EQ_I(n, 4);
    CHECK_EQ_I(PIX[n - 1].alpha, 1);
    CHECK_EQ_I(PIX[n - 1].stencil, 0);
    CHECK(strcmp(glide_pixfmt(PIX[n - 1].mesa_color, 1), "GR_PIXFMT_ARGB_1555") == 0, "ARGB1555");
    CHECK_EQ_I(choose_0190(&sdl, 1, FXC16_ON, 32, &asked), 6);

    single.flags &= ~PFD_DOUBLEBUFFER;
    CHECK_EQ_I(choose_0190(&single, 1, FXC16_OFF, 16, &asked), 5);
    CHECK_EQ_I(choose_0190(&single, 1, FXC16_ON, 16, &asked), 1);
    single.flags |= PFD_DOUBLEBUFFER_DONTCARE;
    CHECK_EQ_I(choose_0190(&single, 1, FXC16_ON, 16, &asked), 1);
}

TEST(every_request_off_chooses_what_0189_chose_and_on_differs_only_by_16bit)
{
    /* the whole matcher, a sweep of requests: off = 0.1.89's index always;
     * on differs only for a Voodoo4/5 24/32-bit request on a 1..16-bpp
     * display, and then lands on a 16-bit format (or none, where 0.1.89 also
     * found a 32-bit one only because the 16-bit table lacks the feature) */
    static const int depths[] = { 0, 16, 24, 32 };
    static const int alphas[] = { 0, 1, 8 };
    static const unsigned int flagsets[] = {
        PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER,
        PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL,
        PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER_DONTCARE,
        PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER | PFD_STEREO,
        PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER | PFD_STEREO_DONTCARE,
        PFD_DRAW_TO_BITMAP | PFD_SUPPORT_OPENGL,
        PFD_DRAW_TO_WINDOW | PFD_SUPPORT_GDI | PFD_SUPPORT_OPENGL,
    };
    int bad = 0, diff = 0, c, d, a, f, napalm, b, asked;
    for (napalm = 0; napalm <= 1; napalm++)
        for (c = 0; c <= 48; c++)
            for (d = 0; d < 4; d++)
                for (a = 0; a < 3; a++)
                    for (f = 0; f < (int) (sizeof flagsets / sizeof flagsets[0]); f++)
                        for (b = 0; b < NBPPS; b++) {
                            const request r = { c, depths[d], alphas[a], 0, flagsets[f], PFD_TYPE_RGBA };
                            const int old = choose_0189(&r, napalm);
                            const int off = choose_0190(&r, napalm, FXC16_OFF, BPPS[b], &asked);
                            const int on = choose_0190(&r, napalm, FXC16_ON, BPPS[b], &asked);
                            if (off != old)
                                bad++;
                            if (on != old) {
                                diff++;
                                if (!(napalm && (c == 24 || c == 32) && BPPS[b] >= 1 && BPPS[b] <= 16
                                      && (on == -1 || PIX[on - 1].color == 16)
                                      && old > 0 && PIX[old - 1].color == 32))
                                    bad++;
                            }
                        }
    CHECK_EQ_I(bad, 0);
    CHECK(diff > 0, "the switch changes something");
}

MUNIT_MAIN("ICD 0.1.90 RETROGL_COLOR16 (fxcolor16.h)", {
    RUN(header_under_test);
    RUN(the_switch_is_on_only_for_1);
    RUN(off_is_the_0189_remap_for_every_request_board_and_display);
    RUN(on_moves_only_a_voodoo45_24_32_bit_request_on_a_16bpp_display);
    RUN(on_leaves_32bit_alone_on_a_display_over_16bpp_or_an_unknown_one);
    RUN(when_the_display_is_not_read_its_value_cannot_matter);
    RUN(quake2s_request_opens_rgb565_only_with_the_switch_on_a_16bpp_display);
    RUN(a_16bit_request_is_matched_as_asked_in_every_mode);
    RUN(alpha_stencil_and_single_buffer_requests_land_where_the_table_says);
    RUN(every_request_off_chooses_what_0189_chose_and_on_differs_only_by_16bit);
})
