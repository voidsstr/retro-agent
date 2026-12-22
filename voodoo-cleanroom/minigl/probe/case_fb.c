/* SPDX-License-Identifier: MIT */
/*
 * case_fb.c - frame-buffer cases: read-back, origin, scissor, culling, rasterisation,
 * transforms, clipping, depth, clears and polygon offset.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence. Included by mglprobe.c.
 *
 * Coordinates are window coordinates throughout: x to the right, y up from the bottom row, as
 * glReadPixels takes them. Under the base projection an object coordinate is a window
 * coordinate. Every case stays below y = H - 24 and out of the frame tag's box.
 * "want" values in res records are what the OpenGL 1.1 specification gives; the probe records
 * what it reads and never decides that a difference is wrong.
 */

/* ---- helpers shared by the case files ---- */

static char g_w[1024];
static char g_rl1[4096], g_rl2[4096], g_rl3[4096];

static const float g_vcol[8][3] = { { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 }, { 1, 1, 0 },
                                    { 0, 1, 1 }, { 1, 0, 1 }, { 1, 1, 1 }, { 0, 0, 0 } };

/* a swap outside fr_end (no tag), recorded so that captures and the call log line up */
static void swapm(const char *why)
{
    swap();
    mark("swap", "n=%i why=%s", g_swaps, why);
}

static char cl(int ri, int x, int y)
{
    return ccode(pxp(ri, x, y));
}

static int lit(const unsigned char *p)
{
    return p[0] >= 64 || p[1] >= 64 || p[2] >= 64;
}

/* n colour letters from (x, y) in steps of (dx, dy) */
static const char *wline(char *out, int ri, int x, int y, int dx, int dy, int n)
{
    int i;
    for (i = 0; i < n; i++)
        out[i] = cl(ri, x + i * dx, y + i * dy);
    out[n] = 0;
    return out;
}

/* the letters of a w x h block, bottom row first */
static const char *wblock(char *out, int ri, int x, int y, int w, int h)
{
    int i, j, k = 0;
    for (j = 0; j < h; j++)
        for (i = 0; i < w; i++)
            out[k++] = cl(ri, x + i, y + j);
    out[k] = 0;
    return out;
}

/* run lengths of the letters along a line, as a comma list of words: k12,r200 */
static const char *rle(char *out, unsigned cap, int ri, int x, int y, int dx, int dy, int n)
{
    pf_buf b;
    int i = 0;
    pf_init(&b, out, cap);
    while (i < n) {
        char c = cl(ri, x + i * dx, y + i * dy);
        int k = i;
        while (k < n && cl(ri, x + k * dx, y + k * dy) == c)
            k++;
        if (i)
            pf_ch(&b, ',');
        pf_ch(&b, c);
        pf_u(&b, (unsigned)(k - i));
        i = k;
    }
    if (b.overflow)
        s_cpy(out, "overflow", cap);
    return out;
}

/* the first and last lit pixel along a line, as offsets from its start (-1: none) */
static void span(int ri, int x, int y, int dx, int dy, int n, int *first, int *last)
{
    int i;
    *first = -1;
    *last = -1;
    for (i = 0; i < n; i++)
        if (lit(pxp(ri, x + i * dx, y + i * dy))) {
            if (*first < 0)
                *first = i;
            *last = i;
        }
}

/* the bounding box (x, y, w, h) of the lit pixels in a window rectangle; returns their count */
static int bbox(int ri, int x0, int y0, int w, int h, int bb[4])
{
    int x, y, n = 0, x1 = 0, y1 = 0;
    bb[0] = bb[1] = bb[2] = bb[3] = 0;
    for (y = y0; y < y0 + h; y++)
        for (x = x0; x < x0 + w; x++)
            if (lit(pxp(ri, x, y))) {
                if (!n) {
                    bb[0] = x;
                    bb[1] = y;
                    x1 = x;
                    y1 = y;
                }
                if (x < bb[0])
                    bb[0] = x;
                if (x > x1)
                    x1 = x;
                if (y > y1)
                    y1 = y;
                n++;
            }
    if (n) {
        bb[2] = x1 - bb[0] + 1;
        bb[3] = y1 - bb[1] + 1;
    }
    return n;
}

/* a frame that clears colour only: the depth buffer keeps the last frame's values */
static void fr_begin_colour(float r, float g, float b)
{
    g_nrq = 0;
    g_far.used = 0;
    st_reset();
    P_glClearColor(r, g, b, 0.0f);
    P_glClear(GL_COLOR_BUFFER_BIT);
}

/* a window rectangle as one quad, counter-clockwise (ccw 1) or clockwise in the coordinates
 * given */
static void quadw(float x0, float y0, float x1, float y1, int ccw)
{
    P_glBegin(GL_QUADS);
    if (ccw) {
        P_glVertex2f(x0, y0);
        P_glVertex2f(x1, y0);
        P_glVertex2f(x1, y1);
        P_glVertex2f(x0, y1);
    } else {
        P_glVertex2f(x0, y0);
        P_glVertex2f(x0, y1);
        P_glVertex2f(x1, y1);
        P_glVertex2f(x1, y0);
    }
    P_glEnd();
}

/* quad3 wound clockwise on the screen */
static void quad3r(float x0, float y0, float x1, float y1, float X)
{
    P_glBegin(GL_QUADS);
    v3q2(x0, y0, X);
    v3q2(x0, y1, X);
    v3q2(x1, y1, X);
    v3q2(x1, y0, X);
    P_glEnd();
}

static void colk(int k)
{
    col3(g_vcol[k][0], g_vcol[k][1], g_vcol[k][2]);
}

/* ---- readbuf: which buffer a read sees, before and after a swap ---- */

static int rb_read(const char *label)
{
    int x = gw / 2 - 4, y = gh / 2 - 1, ri = rd(label, x, y, 8, 2);
    rd_run();
    return cidx(pxp(ri, x + 4, y));
}

static void case_readbuf(void)
{
    int c[6] = { -1, -1, -1, -1, -1, -1 }, k, n;
    const char *why;
    const char *nm[6];
    fr_begin3(1.0f, 0.0f, 0.0f);
    swapm("readbuf-red");
    fr_begin3(0.0f, 1.0f, 0.0f);
    swapm("readbuf-green");
    fr_begin3(0.0f, 0.0f, 1.0f); /* back blue, front green */
    c[0] = rb_read("a");
    P_glFinish();
    Sleep((DWORD)o_pause);
    c[1] = rb_read("b");
    swapm("readbuf-blue"); /* front blue */
    P_glFinish();
    Sleep((DWORD)o_pause);
    c[2] = rb_read("c");
    fr_begin3(1.0f, 1.0f, 0.0f); /* back yellow, front blue */
    c[3] = rb_read("d");
    if (subneed("readbuffer", I_glReadBuffer)) {
        P_glReadBuffer(GL_FRONT);
        c[4] = rb_read("e_front");
        P_glReadBuffer(GL_BACK);
        c[5] = rb_read("f_back");
        chk("readbuffer");
    }
    swapm("readbuf-yellow");
    if (o_readmode >= 0) {
        g_rm = o_readmode;
        why = "forced";
    } else if (c[0] == 4 && c[3] == 3) {
        g_rm = 0;
        why = "back";
    } else if (c[0] == 2 && c[2] == 4 && c[3] == 4) {
        g_rm = 1;
        why = "front";
    } else {
        g_rm = 0;
        why = "unclear";
        rec("note", "what=readmode-unclear");
    }
    for (k = 0; k < 6; k++)
        nm[k] = c[k] < 0 ? "none" : g_cnames[c[k]];
    rec("res", "readmode=%s why=%s a=%s b=%s c=%s d=%s e=%s f=%s", g_rm ? "front" : "back", why,
        nm[0], nm[1], nm[2], nm[3], nm[4], nm[5]);
    fr_begin();
    n = fr_end();
    rec("res", "verify_frame=%i tag=%i ok=%i", n, g_lasttag, g_lasttag == n);
}

/* ---- readconv: 565 to 888 expansion, formats and types, pack alignment ---- */

/* code-centre values: a 5-bit code c drawn as 8c+4, a 6-bit code as 4c+2, so truncation and
 * rounding at any stage agree on the code */
static int ctr5(int c)
{
    return (c << 3) | 4;
}

static int ctr6(int c)
{
    return (c << 2) | 2;
}

static int rc_r(int i)
{
    return ctr5(2 * i);
}

static int rc_g(int i)
{
    return ctr6(4 * i + 1);
}

static int rc_b(int i)
{
    return ctr5(31 - 2 * i);
}

/* bars of every 5- and 6-bit code, 4 x 4 pixels each: red at y 32, green at y 40, blue at 48 */
static void rc_bars(void)
{
    int c;
    P_glShadeModel(GL_FLAT);
    for (c = 0; c < 32; c++) {
        col3((float)ctr5(c) / 255.0f, 0.0f, 0.0f);
        quad(8 + 4 * c, 32, 12 + 4 * c, 36);
        col3(0.0f, 0.0f, (float)ctr5(c) / 255.0f);
        quad(8 + 4 * c, 48, 12 + 4 * c, 52);
    }
    for (c = 0; c < 64; c++) {
        col3(0.0f, (float)ctr6(c) / 255.0f, 0.0f);
        quad(8 + 4 * c, 40, 12 + 4 * c, 44);
    }
}

/* 16 one-pixel columns of distinct colours at x 8-23, y 60-63 */
static void rc_pure(void)
{
    int i;
    P_glShadeModel(GL_FLAT);
    for (i = 0; i < 16; i++) {
        col3((float)rc_r(i) / 255.0f, (float)rc_g(i) / 255.0f, (float)rc_b(i) / 255.0f);
        quad(8 + i, 60, 9 + i, 64);
    }
}

static void case_readconv(void)
{
    static const int al[3] = { 1, 2, 8 };
    unsigned char drawn[64], got[64], pv[48];
    unsigned mixed[64];
    int ri, c, k, nm;
    fr_begin();
    s_dither(0);
    rc_bars();
    rc_pure();
    ri = rd("bars", 8, 32, 256, 20);
    rdx("rgb", 8, 61, 16, 1, GL_RGB, GL_UNSIGNED_BYTE, 3);
    rdx("rgba", 8, 61, 16, 1, GL_RGBA, GL_UNSIGNED_BYTE, 4);
    rdx("bgr", 8, 61, 16, 1, GL_BGR_EXT, GL_UNSIGNED_BYTE, 3);
    rdx("bgra", 8, 61, 16, 1, GL_BGRA_EXT, GL_UNSIGNED_BYTE, 4);
    rdx("luminance", 8, 61, 16, 1, GL_LUMINANCE, GL_UNSIGNED_BYTE, 1);
    rdx("red", 8, 61, 16, 1, GL_RED, GL_UNSIGNED_BYTE, 1);
    rdx("alpha", 8, 61, 16, 1, GL_ALPHA, GL_UNSIGNED_BYTE, 1);
    rdx("float", 8, 61, 16, 1, GL_RGB, GL_FLOAT, 12);
    rdx("ushort", 8, 61, 16, 1, GL_RGB, GL_UNSIGNED_SHORT, 6);
    rdx("stride3x2", 8, 60, 3, 2, GL_RGB, GL_UNSIGNED_BYTE, 3);
    rdx("stride5x3", 8, 60, 5, 3, GL_RGB, GL_UNSIGNED_BYTE, 3);
    if (o_risky) {
        rdx("depth_float", 8, 61, 4, 1, GL_DEPTH_COMPONENT, GL_FLOAT, 4);
        rdx("depth_ushort", 8, 61, 4, 1, GL_DEPTH_COMPONENT, GL_UNSIGNED_SHORT, 2);
    }
    fr_end();
    for (k = 0; k < 3; k++) {
        int n = k == 1 ? 64 : 32, y = 32 + 8 * k;
        nm = 0;
        for (c = 0; c < n; c++) {
            drawn[c] = (unsigned char)(k == 1 ? ctr6(c) : ctr5(c));
            got[c] = pxp(ri, 8 + 4 * c + 1, y + 1)[k];
            if (!blk_uniform(ri, 8 + 4 * c, y, 4, 4))
                mixed[nm++] = (unsigned)c;
        }
        rec("res", "ch=%s codes=%i drawn=%H v=%H mixed=%I", "r\0g\0b" + 2 * k, n, drawn,
            (unsigned)n, got, (unsigned)n, mixed, (unsigned)nm);
    }
    for (c = 0; c < 16; c++) {
        pv[3 * c] = (unsigned char)rc_r(c);
        pv[3 * c + 1] = (unsigned char)rc_g(c);
        pv[3 * c + 2] = (unsigned char)rc_b(c);
    }
    rec("res", "pure x=8 y=61 drawn=%H", pv, 48u);
    if (!subneed("pack", I_glPixelStorei))
        return;
    for (k = 0; k < 3; k++) {
        fr_begin();
        s_dither(0);
        rc_pure();
        s_pack(al[k]);
        rdx("stride3x2", 8, 60, 3, 2, GL_RGB, GL_UNSIGNED_BYTE, 3);
        rdx("stride5x3", 8, 60, 5, 3, GL_RGB, GL_UNSIGNED_BYTE, 3);
        rdx("rgba3x2", 8, 60, 3, 2, GL_RGBA, GL_UNSIGNED_BYTE, 4);
        rdx("lum5x3", 8, 60, 5, 3, GL_LUMINANCE, GL_UNSIGNED_BYTE, 1);
        fr_end();
    }
}

/* ---- readknown: a frame of exactly known pixels ---- */

static void case_readknown(void)
{
    int ri, rc, k, x, y, match = 0, bx = -1, by = -1;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    for (k = 0; k < 8; k++) {
        col3((float)(k & 1), (float)((k >> 1) & 1), (float)((k >> 2) & 1));
        quad(8 + 32 * k, 64, 40 + 32 * k, 96);
    }
    col3(1.0f, 1.0f, 1.0f);
    for (y = 0; y < 32; y++)
        for (x = (y & 1) ^ 1; x < 32; x += 2)
            quad(280 + x, 64 + y, 281 + x, 65 + y);
    ri = rd("bars", 8, 64, 256, 32);
    rc = rd("checker", 280, 64, 32, 32);
    rd("checker_off1", 281, 65, 4, 4);
    rd("checker_off2", 282, 67, 4, 4);
    rd("bar_edge", 37, 70, 6, 1);
    rd("bar_corner", 39, 95, 2, 2);
    if (o_risky) {
        rd("edge_left", -2, 70, 4, 1);
        rd("edge_right", gw - 2, 70, 4, 1);
        rd("edge_bottom", 70, -2, 1, 4);
        rd("edge_top", 70, gh - 2, 1, 4);
    }
    fr_end();
    for (k = 0; k < 8; k++) {
        const unsigned char *p = pxp(ri, 24 + 32 * k, 80);
        rec("res", "bar=%i want=%s got=%s uniform=%i v=%H", k, g_cnames[k], cname(p),
            blk_uniform(ri, 8 + 32 * k, 64, 32, 32), p, 3u);
    }
    for (y = 0; y < 32; y++)
        for (x = 0; x < 32; x++) {
            int want = ((x + y) & 1) ? 7 : 0;
            if (cidx(pxp(rc, 280 + x, 64 + y)) == want)
                match++;
            else if (bx < 0) {
                bx = x;
                by = y;
            }
        }
    rec("res", "checker match=%i of=1024 first_bad=%i,%i", match, bx, by);
}

/* ---- origin: the rows at y = 0 and y = H - 1 in both 2D conventions, viewports ---- */

static void origin_res(const char *conv, int ra, int rb, int r1, int r2, int r3)
{
    rec("res", "conv=%s col=20 y0=0 s=%s", conv, wline(g_w, ra, 20, 0, 0, 1, 8));
    rec("res", "conv=%s col=20 y0=%i s=%s", conv, gh - 8, wline(g_w, rb, 20, gh - 8, 0, 1, 8));
    rec("res", "conv=%s corner=ll x=0 y=0 s=%s", conv, wblock(g_w, r1, 0, 0, 2, 2));
    rec("res", "conv=%s corner=lr x=%i y=0 s=%s", conv, gw - 2, wblock(g_w, r2, gw - 2, 0, 2, 2));
    rec("res", "conv=%s corner=ul x=0 y=%i s=%s", conv, gh - 2, wblock(g_w, r3, 0, gh - 2, 2, 2));
}

static void case_origin(void)
{
    int ra, rb, r1, r2, r3, r4;
    int conv;
    for (conv = 0; conv < 2; conv++) {
        fr_begin();
        s_dither(0);
        if (conv)
            proj_q2_2d(); /* y down: object row 0 is the top of the window */
        P_glShadeModel(GL_FLAT);
        colk(0);
        quad(16, 0, 256, 1);
        colk(1);
        quad(16, 1, 256, 2);
        colk(2);
        quad(16, gh - 2, 256, gh - 1);
        colk(6);
        quad(16, gh - 1, 256, gh);
        colk(3);
        quad(0, 0, 1, 1);
        colk(5);
        quad(0, gh - 1, 1, gh);
        colk(4); /* lower right on the window in both conventions; the upper right is the tag */
        if (conv)
            quad(gw - 1, gh - 1, gw, gh);
        else
            quad(gw - 1, 0, gw, 1);
        ra = rd("col_low", 20, 0, 1, 8);
        rb = rd("col_high", 20, gh - 8, 1, 8);
        r1 = rd("corner_ll", 0, 0, 2, 2);
        r2 = rd("corner_lr", gw - 2, 0, 2, 2);
        r3 = rd("corner_ul", 0, gh - 2, 2, 2);
        fr_end();
        origin_res(conv ? "q2" : "gl", ra, rb, r1, r2, r3);
    }
    /* a viewport at (100, 50) of 200 x 100, its own pixel projection */
    fr_begin();
    s_dither(0);
    P_glViewport(100, 50, 200, 100);
    P_glMatrixMode(GL_PROJECTION);
    P_glLoadIdentity();
    P_glOrtho(0.0, 200.0, 0.0, 100.0, -1.0, 1.0);
    P_glMatrixMode(GL_MODELVIEW);
    P_glShadeModel(GL_FLAT);
    colk(0);
    quad(0, 0, 200, 100);
    colk(1);
    quad(0, 0, 200, 1);
    colk(2);
    quad(0, 99, 200, 100);
    colk(3);
    quad(0, 0, 1, 100);
    colk(4);
    quad(199, 0, 200, 100);
    r1 = rd("vp_col_low", 150, 45, 1, 11);
    r2 = rd("vp_col_high", 150, 144, 1, 11);
    r3 = rd("vp_row_left", 95, 100, 11, 1);
    r4 = rd("vp_row_right", 294, 100, 11, 1);
    fr_end();
    rec("res", "conv=viewport vp=100,50,200,100 col=150 y0=45 s=%s", wline(g_w, r1, 150, 45, 0, 1, 11));
    rec("res", "conv=viewport vp=100,50,200,100 col=150 y0=144 s=%s",
        wline(g_w, r2, 150, 144, 0, 1, 11));
    rec("res", "conv=viewport vp=100,50,200,100 row=100 x0=95 s=%s", wline(g_w, r3, 95, 100, 1, 0, 11));
    rec("res", "conv=viewport vp=100,50,200,100 row=100 x0=294 s=%s",
        wline(g_w, r4, 294, 100, 1, 0, 11));
}

/* ---- scissor ---- */

typedef struct scbox {
    const char *name;
    int x, y, w, h;
    int rx, ry, rw, rh; /* the read around it */
    int ri;
} scbox;

static void sc_clip(int *x, int *y, int *w, int *h)
{
    int x0 = *x < 0 ? 0 : *x, y0 = *y < 0 ? 0 : *y;
    int x1 = *x + *w > gw ? gw : *x + *w, y1 = *y + *h > gh ? gh : *y + *h;
    *x = x0;
    *y = y0;
    *w = x1 > x0 ? x1 - x0 : 0;
    *h = y1 > y0 ? y1 - y0 : 0;
    if (!*w || !*h)
        *x = *y = *w = *h = 0;
}

static void case_scissor(void)
{
    scbox t[7];
    static const char *const nm[7] = { "row", "col", "empty", "neg", "right", "bottom", "zero_w" };
    const int bx[7][4] = { { 10, 20, 100, 1 }, { 150, 20, 1, 50 }, { 200, 20, 0, 0 },
                           { -5, 100, 20, 10 }, { gw - 10, 100, 50, 10 }, { 300, -5, 10, 10 },
                           { 350, 20, 0, 10 } };
    int f, i, bb[4], n, w[4];
    for (i = 0; i < 7; i++) {
        t[i].name = nm[i];
        t[i].x = bx[i][0];
        t[i].y = bx[i][1];
        t[i].w = bx[i][2];
        t[i].h = bx[i][3];
        t[i].rx = t[i].x - 4;
        t[i].ry = t[i].y - 4;
        t[i].rw = t[i].w + 8;
        t[i].rh = t[i].h + 8;
        sc_clip(&t[i].rx, &t[i].ry, &t[i].rw, &t[i].rh);
    }
    for (f = 0; f < 2; f++) { /* 0: scissored clears, 1: scissored draws */
        fr_begin();
        s_dither(0);
        P_glShadeModel(GL_FLAT);
        P_glEnable(GL_SCISSOR_TEST);
        for (i = 0; i < 7; i++) {
            P_glScissor(t[i].x, t[i].y, t[i].w, t[i].h);
            if (f) {
                colk(i);
                quad(0, 0, gw, gh);
            } else {
                P_glClearColor(g_vcol[i][0], g_vcol[i][1], g_vcol[i][2], 0.0f);
                P_glClear(GL_COLOR_BUFFER_BIT);
            }
        }
        P_glDisable(GL_SCISSOR_TEST);
        chk("scissor");
        for (i = 0; i < 7; i++)
            t[i].ri = rd(t[i].name, t[i].rx, t[i].ry, t[i].rw, t[i].rh);
        fr_end();
        for (i = 0; i < 7; i++) {
            w[0] = t[i].x;
            w[1] = t[i].y;
            w[2] = t[i].w;
            w[3] = t[i].h;
            sc_clip(&w[0], &w[1], &w[2], &w[3]);
            n = bbox(t[i].ri, t[i].rx, t[i].ry, t[i].rw, t[i].rh, bb);
            rec("res", "form=%s region=%s box=%r want=%r n=%i bbox=%r", f ? "draw" : "clear",
                t[i].name, t[i].x, t[i].y, t[i].w, t[i].h, w[0], w[1], w[2], w[3], n, bb[0],
                bb[1], bb[2], bb[3]);
        }
    }
    /* control: a scissor box set while the test is off changes nothing */
    fr_begin();
    s_dither(0);
    P_glScissor(10, 10, 4, 4);
    P_glClearColor(1.0f, 1.0f, 1.0f, 0.0f);
    P_glClear(GL_COLOR_BUFFER_BIT);
    colk(0);
    quad(100, 100, 200, 200);
    t[0].ri = rd("control_clear", gw / 2 - 2, 60, 4, 1);
    t[1].ri = rd("control_draw", 150, 150, 4, 1);
    fr_end();
    rec("res", "form=control box=10,10,4,4 clear=%s draw=%s", cname(pxp(t[0].ri, gw / 2, 60)),
        cname(pxp(t[1].ri, 151, 150)));
}

/* ---- cull ---- */

static const char g_cullcfg[] = "off,back,front,both,cw_back,cw_front";

/* culling configuration k of g_cullcfg; 0 if it needs glFrontFace and that is missing */
static int cull_set(int k)
{
    if (k >= 4 && !have(I_glFrontFace))
        return 0;
    if (k >= 4)
        s_frontface(GL_CW);
    else if (g_touch & T_FRONTFACE)
        P_glFrontFace(GL_CCW);
    if (k == 0) {
        P_glDisable(GL_CULL_FACE);
        return 1;
    }
    P_glEnable(GL_CULL_FACE);
    P_glCullFace(k == 1 || k == 4 ? GL_BACK : k == 2 || k == 5 ? GL_FRONT : GL_FRONT_AND_BACK);
    return 1;
}

static void case_cull(void)
{
    int conv, k, w, ri, ok[6];
    unsigned dr[6];
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    colk(6);
    for (conv = 0; conv < 2; conv++) {
        if (conv)
            proj_q2_2d();
        else
            proj_px();
        for (k = 0; k < 6; k++) {
            ok[k] = cull_set(k);
            if (!ok[k])
                continue;
            for (w = 0; w < 2; w++) {
                float x0 = (float)(8 + 40 * (conv * 2 + w)), y0 = (float)(8 + 40 * k);
                if (conv) /* Quake II's 2D: object y = H - window y; the winding is in object terms */
                    quadw(x0, (float)gh - (y0 + 32.0f), x0 + 32.0f, (float)gh - y0, !w);
                else
                    quadw(x0, y0, x0 + 32.0f, y0 + 32.0f, !w);
            }
        }
    }
    cull_set(0);
    ri = rd("grid", 8, 8, 152, 232);
    fr_end();
    for (conv = 0; conv < 2; conv++)
        for (w = 0; w < 2; w++) {
            for (k = 0; k < 6; k++)
                dr[k] = ok[k] ? (unsigned)lit(pxp(ri, 24 + 40 * (conv * 2 + w), 24 + 40 * k))
                              : (unsigned)-1;
            rec("res", "conv=%s wind=%s cfg=%L drawn=%I", conv ? "q2" : "gl", w ? "cw" : "ccw",
                g_cullcfg, dr, 6u);
        }
    /* Quake II's 3D projection: screen-CCW and screen-CW quads at distance 100 */
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_FLAT);
    colk(6);
    for (k = 0; k < 3; k++) {
        if (k == 0)
            P_glDisable(GL_CULL_FACE);
        else {
            P_glEnable(GL_CULL_FACE);
            P_glCullFace(k == 1 ? GL_FRONT : GL_BACK);
        }
        for (w = 0; w < 2; w++) {
            float x0 = (float)(8 + 40 * w), y0 = (float)(280 + 40 * k);
            if (w)
                quad3r(x0, y0, x0 + 32.0f, y0 + 32.0f, 100.0f);
            else
                quad3(x0, y0, x0 + 32.0f, y0 + 32.0f, 100.0f);
        }
    }
    P_glDisable(GL_CULL_FACE);
    ri = rd("grid3d", 8, 280, 72, 112);
    fr_end();
    for (w = 0; w < 2; w++) {
        for (k = 0; k < 3; k++)
            dr[k] = (unsigned)lit(pxp(ri, 24 + 40 * w, 296 + 40 * k));
        rec("res", "conv=q2_3d wind=%s cfg=off,front,back drawn=%I", w ? "cw" : "ccw", dr, 3u);
    }
}

/* ---- fancull: cull sign and provoking vertex per primitive ---- */

static const float fc_tris[12] = { 8, 8, 30, 8, 8, 30, 56, 56, 34, 56, 56, 34 };
static const float fc_strip[10] = { 8, 56, 8, 8, 32, 56, 32, 8, 56, 56 };
static const float fc_fan[10] = { 8, 8, 56, 8, 56, 40, 36, 56, 8, 48 };
static const float fc_poly[10] = { 8, 8, 56, 8, 60, 36, 32, 58, 4, 36 };
static const float fc_quads[8] = { 8, 8, 56, 8, 56, 56, 8, 56 };
static const float fc_qstrip[12] = { 8, 56, 8, 8, 32, 56, 32, 8, 56, 56, 56, 8 };

typedef struct prim {
    const char *name;
    GLenum mode;
    int n;
    const float *v;
} prim;

static const prim g_fcprim[6] = { { "tris", GL_TRIANGLES, 6, fc_tris },
                                  { "strip", GL_TRIANGLE_STRIP, 5, fc_strip },
                                  { "fan", GL_TRIANGLE_FAN, 5, fc_fan },
                                  { "polygon", GL_POLYGON, 5, fc_poly },
                                  { "quads", GL_QUADS, 4, fc_quads },
                                  { "quad_strip", GL_QUAD_STRIP, 6, fc_qstrip } };

/* vertex k gets colour k mod 6 (r g b y c m), so a flat-shaded result names its vertex */
static void prim_draw(const prim *p, float cx, float cy, int mirror)
{
    int i;
    P_glBegin(p->mode);
    for (i = 0; i < p->n; i++) {
        float x = p->v[2 * i];
        colk(i % 6);
        P_glVertex2f(cx + (mirror ? 64.0f - x : x), cy + p->v[2 * i + 1]);
    }
    P_glEnd();
}

static void case_fancull(void)
{
    static const int sp[4] = { 11, 25, 39, 53 };
    int p, w, c, ri, i, j;
    char s[20];
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    for (p = 0; p < 6; p++)
        for (w = 0; w < 2; w++)
            for (c = 0; c < 2; c++) {
                if (c) {
                    P_glEnable(GL_CULL_FACE);
                    P_glCullFace(GL_BACK);
                } else {
                    P_glDisable(GL_CULL_FACE);
                }
                prim_draw(&g_fcprim[p], (float)(8 + 72 * p), (float)(8 + 72 * (w * 2 + c)), w);
            }
    P_glDisable(GL_CULL_FACE);
    ri = rd("grid", 8, 8, 424, 280);
    fr_end();
    for (p = 0; p < 6; p++)
        for (w = 0; w < 2; w++)
            for (c = 0; c < 2; c++) {
                int cx = 8 + 72 * p, cy = 8 + 72 * (w * 2 + c), k = 0;
                for (j = 0; j < 4; j++)
                    for (i = 0; i < 4; i++)
                        s[k++] = cl(ri, cx + sp[i], cy + sp[j]);
                s[k] = 0;
                rec("res", "prim=%s wind=%s cull=%s samples=11,25,39,53 s=%s", g_fcprim[p].name,
                    w ? "back" : "front", c ? "back" : "off", s);
            }
}

/* ---- triorder: how quads, quad strips and polygons are split, smooth-shaded ---- */

static const float to_quad[8] = { 8, 8, 56, 8, 56, 56, 8, 56 };
static const float to_qstrip[8] = { 8, 8, 8, 56, 56, 8, 56, 56 };
static const float to_hex[12] = { 58, 32, 45, 54.5f, 19, 54.5f, 6, 32, 19, 9.5f, 45, 9.5f };

typedef struct tov {
    const char *name;
    GLenum mode;
    int n;
    const float *v;
    int white;
} tov;

static void case_triorder(void)
{
    static const tov t[8] = { { "quads_a", GL_QUADS, 4, to_quad, 0 },
                              { "quads_b", GL_QUADS, 4, to_quad, 1 },
                              { "poly4_a", GL_POLYGON, 4, to_quad, 0 },
                              { "poly4_b", GL_POLYGON, 4, to_quad, 1 },
                              { "qstrip_a", GL_QUAD_STRIP, 4, to_qstrip, 0 },
                              { "qstrip_b", GL_QUAD_STRIP, 4, to_qstrip, 1 },
                              { "hex_polygon", GL_POLYGON, 6, to_hex, 0 },
                              { "hex_fan", GL_TRIANGLE_FAN, 6, to_hex, 0 } };
    static const int sp[5] = { 6, 19, 32, 45, 58 };
    unsigned char v[25];
    int k, i, j, ri;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_SMOOTH);
    for (k = 0; k < 8; k++) {
        float cx = (float)(8 + 72 * k), cy = 300.0f;
        P_glBegin(t[k].mode);
        for (i = 0; i < t[k].n; i++) {
            colk(i == t[k].white ? 6 : 7);
            P_glVertex2f(cx + t[k].v[2 * i], cy + t[k].v[2 * i + 1]);
        }
        P_glEnd();
    }
    ri = rd("cells", 8, 300, 568, 64);
    fr_end();
    for (k = 0; k < 8; k++) {
        for (j = 0; j < 5; j++)
            for (i = 0; i < 5; i++)
                v[5 * j + i] = pxp(ri, 8 + 72 * k + sp[i], 300 + sp[j])[0];
        rec("res", "prim=%s white_vertex=%i samples=6,19,32,45,58 v=%H", t[k].name, t[k].white, v,
            25u);
    }
}

/* ---- xform: matrices read back, and points through them ---- */

static void xf_get(const char *seq, GLenum which)
{
    rec("in", "seq=%s matrix=%s", seq, which == GL_PROJECTION_MATRIX ? "projection" : "modelview");
    getf(which);
}

static void q2view(float roll, float pitch, float yaw)
{
    P_glRotatef(-90.0f, 1.0f, 0.0f, 0.0f);
    P_glRotatef(90.0f, 0.0f, 0.0f, 1.0f);
    P_glRotatef(-roll, 1.0f, 0.0f, 0.0f);
    P_glRotatef(-pitch, 0.0f, 1.0f, 0.0f);
    P_glRotatef(-yaw, 0.0f, 0.0f, 1.0f);
}

static void xf_run(void)
{
    static const float ang[4][6] = { { 0, 0, 0, 0, 0, 0 },
                                     { 10, 30, 45, 100, -200, 50 },
                                     { -5.5f, 90, 270, 1234.5f, 0.25f, -64 },
                                     { 0, -89.9f, 179.9f, -4096, 4096, 8 } };
    static const char *const an[4] = { "q2view_0", "q2view_1", "q2view_2", "q2view_3" };
    static const GLfloat m1[16] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16 };
    static const GLfloat m2[16] = { 0.5f, 0, 0, 0, 0, 0.25f, 0, 0, 0, 0, 2, 0, 1, -1, 3, 1 };
    int i;
    P_glMatrixMode(GL_MODELVIEW);
    P_glLoadIdentity();
    xf_get("identity", GL_MODELVIEW_MATRIX);
    P_glRotatef(90.0f, 1.0f, 0.0f, 0.0f);
    xf_get("rx90", GL_MODELVIEW_MATRIX);
    P_glLoadIdentity();
    P_glRotatef(-90.0f, 1.0f, 0.0f, 0.0f);
    P_glRotatef(90.0f, 0.0f, 0.0f, 1.0f);
    xf_get("q2base", GL_MODELVIEW_MATRIX);
    for (i = 0; i < 4; i++) {
        P_glLoadIdentity();
        q2view(ang[i][2], ang[i][0], ang[i][1]);
        P_glTranslatef(-ang[i][3], -ang[i][4], -ang[i][5]);
        rec("in", "seq=%s pitch=%f yaw=%f roll=%f org=%f,%f,%f", an[i], (double)ang[i][0],
            (double)ang[i][1], (double)ang[i][2], (double)ang[i][3], (double)ang[i][4],
            (double)ang[i][5]);
        xf_get(an[i], GL_MODELVIEW_MATRIX);
    }
    P_glLoadIdentity();
    P_glRotatef(37.0f, 0.0f, 0.0f, 1.0f);
    xf_get("rz37", GL_MODELVIEW_MATRIX);
    P_glLoadIdentity();
    P_glRotatef(37.0f, 1.0f, 1.0f, 1.0f);
    xf_get("r37_axis111", GL_MODELVIEW_MATRIX);
    P_glLoadIdentity();
    P_glRotatef(37.0f, 0.0f, 0.0f, 0.0f);
    xf_get("r37_axis000", GL_MODELVIEW_MATRIX);
    P_glLoadIdentity();
    P_glRotatef(720.5f, 0.0f, 1.0f, 0.0f);
    xf_get("ry720_5", GL_MODELVIEW_MATRIX);
    P_glLoadIdentity();
    P_glRotatef(-0.001f, 1.0f, 0.0f, 0.0f);
    xf_get("rx_tiny", GL_MODELVIEW_MATRIX);
    P_glLoadIdentity();
    P_glScalef(2.0f, 3.0f, 4.0f);
    P_glTranslatef(5.0f, 6.0f, 7.0f);
    xf_get("scale_translate", GL_MODELVIEW_MATRIX);
    P_glLoadMatrixf(m1);
    xf_get("load", GL_MODELVIEW_MATRIX);
    if (subneed("multmatrix", I_glMultMatrixf)) {
        P_glLoadMatrixf(m1);
        P_glMultMatrixf(m2);
        xf_get("load_mult", GL_MODELVIEW_MATRIX);
    }
    P_glLoadIdentity();
    P_glPushMatrix();
    P_glPushMatrix();
    P_glPushMatrix();
    P_glTranslatef(1.0f, 2.0f, 3.0f);
    rec("in", "seq=push3");
    getf(GL_MODELVIEW_STACK_DEPTH);
    xf_get("push3", GL_MODELVIEW_MATRIX);
    P_glPopMatrix();
    P_glPopMatrix();
    P_glPopMatrix();
    rec("in", "seq=pop3");
    getf(GL_MODELVIEW_STACK_DEPTH);
    xf_get("pop3", GL_MODELVIEW_MATRIX);
    chk("stack");
    if (o_risky) {
        P_glPopMatrix();
        rec("in", "seq=underflow err=%x", P_glGetError());
        getf(GL_MODELVIEW_STACK_DEPTH);
    }
    P_glMatrixMode(GL_PROJECTION);
    P_glLoadIdentity();
    P_glFrustum(-4.0, 4.0, -3.0, 3.0, 4.0, 4096.0);
    xf_get("frustum_q2", GL_PROJECTION_MATRIX);
    P_glLoadIdentity();
    P_glFrustum(-4.00000011920928955078125, 4.00000011920928955078125, -3.0, 3.0, 4.0, 4096.0);
    xf_get("frustum_q2_float_aspect", GL_PROJECTION_MATRIX);
    P_glLoadIdentity();
    P_glOrtho(0.0, (double)gw, (double)gh, 0.0, -99999.0, 99999.0);
    xf_get("ortho_q2", GL_PROJECTION_MATRIX);
    P_glLoadIdentity();
    P_glOrtho(0.0, (double)gw, 0.0, (double)gh, -1.0, 1.0);
    xf_get("ortho_px", GL_PROJECTION_MATRIX);
    P_glMatrixMode(GL_MODELVIEW);
    P_glLoadIdentity();
}

/* a world vertex from Quake II camera coordinates (forward f, left l, up u) for view k:
 * 0 all angles 0, 1 yaw 90, 2 yaw 180, 3 roll 180 */
static void vcam(int k, float f, float l, float u)
{
    if (k == 1)
        P_glVertex3f(-l, f, u);
    else if (k == 2)
        P_glVertex3f(-f, -l, u);
    else if (k == 3)
        P_glVertex3f(f, -l, -u);
    else
        P_glVertex3f(f, l, u);
}

/* a 2 x 2 pixel marker centred on window (xw, yw) at distance F, through view k */
static void marker(int k, float xw, float yw, float F)
{
    float l0, u0, l1, u1;
    q2pt(xw - 1.25f, yw - 1.25f, F, &l0, &u0);
    q2pt(xw + 1.25f, yw + 1.25f, F, &l1, &u1);
    P_glBegin(GL_QUADS);
    vcam(k, F, l0, u0);
    vcam(k, F, l1, u0);
    vcam(k, F, l1, u1);
    vcam(k, F, l0, u1);
    P_glEnd();
}

static void xf_points(void)
{
    static const char *const vn[4] = { "zero", "yaw90", "yaw180", "roll180" };
    static const float va[4][3] = { { 0, 0, 0 }, { 0, 0, 90 }, { 0, 0, 180 }, { 180, 0, 0 } };
    int pts[3][2], k, i, x, y, ri[3];
    pts[0][0] = gw / 4;
    pts[0][1] = gh / 4;
    pts[1][0] = gw / 2;
    pts[1][1] = gh / 2;
    pts[2][0] = 3 * gw / 4;
    pts[2][1] = 3 * gh / 4;
    for (k = 0; k < 4; k++) {
        fr_begin();
        s_dither(0);
        proj_q2_3d();
        P_glRotatef(-va[k][0], 1.0f, 0.0f, 0.0f);
        P_glRotatef(-va[k][1], 0.0f, 1.0f, 0.0f);
        P_glRotatef(-va[k][2], 0.0f, 0.0f, 1.0f);
        P_glShadeModel(GL_FLAT);
        for (i = 0; i < 3; i++) {
            colk(i);
            marker(k, (float)pts[i][0], (float)pts[i][1], 100.0f);
        }
        for (i = 0; i < 3; i++)
            ri[i] = rd("marker", pts[i][0] - 4, pts[i][1] - 4, 8, 8);
        fr_end();
        for (i = 0; i < 3; i++) {
            int n = 0, sx = 0, sy = 0;
            for (y = pts[i][1] - 4; y < pts[i][1] + 4; y++)
                for (x = pts[i][0] - 4; x < pts[i][0] + 4; x++)
                    if (lit(pxp(ri[i], x, y))) {
                        n++;
                        sx += 16 * x + 8;
                        sy += 16 * y + 8;
                    }
            rec("res", "view=%s pt=%i want16=%i,%i n=%i c16=%i,%i", vn[k], i, 16 * pts[i][0],
                16 * pts[i][1], n, n ? sx / n : -1, n ? sy / n : -1);
        }
    }
}

static void case_xform(void)
{
    static const unsigned cw[2] = { 0x007fu, 0x037fu };
    int i;
    for (i = 0; i < 2; i++) {
        fpu_set(cw[i]);
        rec("in", "fpucw=%x", fpu_get());
        xf_run();
        rec("in", "fpucw_after=%x", fpu_get());
    }
    fpu_set(fpu_want());
    xf_points();
}

/* ---- snap: edges at sixteenths of a pixel ---- */

static void snap_res(const char *sub, int ri, int x, int y, int dx, int dy, int ax, int ay, int n,
                     float e0)
{
    unsigned first[17], last[17];
    int k, f, l;
    for (k = 0; k <= 16; k++) {
        span(ri, x + k * ax, y + k * ay, dx, dy, n, &f, &l);
        first[k] = (unsigned)(f < 0 ? -1 : (dx ? x + f : y + f));
        last[k] = (unsigned)(l < 0 ? -1 : (dx ? x + l : y + l));
    }
    rec("res", "sub=%s edge0=%f step=f:3d800000 first=%I last=%I", sub, (double)e0, first, 17u,
        last, 17u);
}

static void case_snap(void)
{
    int k, rx, ry, rxf, ryf;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    colk(6);
    for (k = 0; k <= 16; k++) {
        float f = (float)k / 16.0f;
        quad(100.0f + f, (float)(10 + 2 * k), 120.0f + f, (float)(11 + 2 * k));
        quad((float)(200 + 2 * k), 100.0f + f, (float)(201 + 2 * k), 120.0f + f);
        quad(400.0f + f, (float)(10 + 2 * k), 420.0f + f, (float)(11 + 2 * k));
        quad((float)(300 + 2 * k), 300.0f + f, (float)(301 + 2 * k), 320.0f + f);
    }
    rx = rd("x", 96, 10, 28, 34);
    ry = rd("y", 200, 96, 34, 28);
    rxf = rd("x_far", 396, 10, 28, 34);
    ryf = rd("y_far", 300, 296, 34, 28);
    fr_end();
    snap_res("x", rx, 96, 10, 1, 0, 0, 2, 28, 100.0f);
    snap_res("y", ry, 200, 96, 0, 1, 2, 0, 28, 100.0f);
    snap_res("x_far", rxf, 396, 10, 1, 0, 0, 2, 28, 400.0f);
    snap_res("y_far", ryf, 300, 296, 0, 1, 2, 0, 28, 300.0f);
}

/* ---- clip: near, far and side planes, R_PolyBlend's quad, the guard band ---- */

static void clip_near(void)
{
    int rc, rr, f, l;
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_SMOOTH);
    P_glBegin(GL_QUADS); /* the floor at Z = -2 from X = 2 (red) to 40 (blue) */
    colk(0);
    P_glVertex3f(2.0f, 20.0f, -2.0f);
    P_glVertex3f(2.0f, -20.0f, -2.0f);
    colk(2);
    P_glVertex3f(40.0f, -20.0f, -2.0f);
    P_glVertex3f(40.0f, 20.0f, -2.0f);
    P_glEnd();
    P_glBegin(GL_QUADS); /* a wall at Y = -3 from X = 2 (green) to 40 (yellow) */
    colk(1);
    P_glVertex3f(2.0f, -3.0f, -1.0f);
    P_glVertex3f(2.0f, -3.0f, 1.0f);
    colk(3);
    P_glVertex3f(40.0f, -3.0f, 1.0f);
    P_glVertex3f(40.0f, -3.0f, -1.0f);
    P_glEnd();
    rc = rd("floor_column", gw / 2, 0, 1, gh / 2);
    rr = rd("wall_row", gw / 2, gh / 2, gw / 2, 1);
    fr_end();
    span(rc, gw / 2, 0, 0, 1, gh / 2, &f, &l);
    rec("res", "sub=near floor_y=%i,%i want_near_y=%f near_px=%H", f, l, (double)gh / 6.0,
        pxp(rc, gw / 2, f < 0 ? 0 : f), 3u);
    span(rr, gw / 2, gh / 2, 1, 0, gw / 2, &f, &l);
    rec("res", "sub=near wall_x=%i,%i want_near_x=%f near_px=%H", f < 0 ? -1 : gw / 2 + f,
        l < 0 ? -1 : gw / 2 + l, 0.875 * (double)gw, pxp(rr, gw / 2 + (l < 0 ? 0 : l), gh / 2), 3u);
}

static void clip_far(void)
{
    int rc, rr, f, l;
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glEnable(GL_DEPTH_TEST);
    P_glDepthFunc(GL_LEQUAL);
    P_glShadeModel(GL_SMOOTH);
    P_glBegin(GL_QUADS); /* the floor at Z = -200 from X = 3000 (red) to 6000 (blue) */
    colk(0);
    P_glVertex3f(3000.0f, 3000.0f, -200.0f);
    P_glVertex3f(3000.0f, -3000.0f, -200.0f);
    colk(2);
    P_glVertex3f(6000.0f, -3000.0f, -200.0f);
    P_glVertex3f(6000.0f, 3000.0f, -200.0f);
    P_glEnd();
    P_glShadeModel(GL_FLAT);
    colk(3);
    quad3(300, 300, 340, 340, 5000.0f);
    colk(1);
    quad3(360, 300, 380, 340, 4095.0f);
    colk(4);
    quad3(390, 300, 410, 340, 4097.0f);
    rc = rd("far_column", gw / 2, gh / 2 - 32, 1, 32);
    rr = rd("far_row", 296, 320, 120, 1);
    fr_end();
    span(rc, gw / 2, gh / 2 - 32, 0, 1, 32, &f, &l);
    rec("res", "sub=far floor_y=%i,%i want_y=%f,%f", f < 0 ? -1 : gh / 2 - 32 + f,
        l < 0 ? -1 : gh / 2 - 32 + l, (1.0 - (4.0 / 3.0) * (200.0 / 3000.0)) * 0.5 * (double)gh,
        (1.0 - (4.0 / 3.0) * (200.0 / 4096.0)) * 0.5 * (double)gh);
    rec("res", "sub=far x5000=%s x4095=%s x4097=%s", cname(pxp(rr, 320, 320)),
        cname(pxp(rr, 370, 320)), cname(pxp(rr, 400, 320)));
}

static void clip_polyblend(float a)
{
    unsigned char v[15];
    int ri[5], i;
    const int px[5][2] = { { gw / 2, gh / 2 }, { 1, 1 }, { gw - 2, 1 }, { 1, gh - 24 },
                           { gw - 150, gh - 24 } };
    fr_begin3(0.5f, 0.5f, 0.5f);
    s_dither(0);
    proj_q2_3d(); /* R_PolyBlend: the rotations only, blend on, depth and texture off */
    P_glEnable(GL_BLEND);
    P_glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    P_glColor4f(1.0f, 0.0f, 0.0f, a);
    P_glBegin(GL_QUADS);
    P_glVertex3f(10.0f, 100.0f, 100.0f);
    P_glVertex3f(10.0f, -100.0f, 100.0f);
    P_glVertex3f(10.0f, -100.0f, -100.0f);
    P_glVertex3f(10.0f, 100.0f, -100.0f);
    P_glEnd();
    P_glDisable(GL_BLEND);
    for (i = 0; i < 5; i++)
        ri[i] = rd("polyblend", px[i][0] - 1, px[i][1], 2, 1);
    fr_end();
    for (i = 0; i < 5; i++)
        memcpy(v + 3 * i, pxp(ri[i], px[i][0], px[i][1]), 3);
    rec("res", "sub=polyblend alpha=%f over=f:3f000000 points=centre,ll,lr,ul,ur v=%H", (double)a, v, 15u);
}

static void clip_sides(void)
{
    static const char *const nm[4] = { "row_bottom", "row_top", "col_left", "col_right" };
    int ri[4], i, n, k, x0[4], y0[4], dx[4], dy[4], len[4];
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_SMOOTH);
    P_glBegin(GL_QUADS);
    colk(0);
    v3q2(-200.0f, -100.0f, 100.0f);
    colk(1);
    v3q2((float)gw + 200.0f, -100.0f, 100.0f);
    colk(2);
    v3q2((float)gw + 200.0f, (float)gh + 100.0f, 100.0f);
    colk(6);
    v3q2(-200.0f, (float)gh + 100.0f, 100.0f);
    P_glEnd();
    x0[0] = 0, y0[0] = 0, dx[0] = 1, dy[0] = 0, len[0] = gw;
    x0[1] = 0, y0[1] = gh - 24, dx[1] = 1, dy[1] = 0, len[1] = gw;
    x0[2] = 0, y0[2] = 0, dx[2] = 0, dy[2] = 1, len[2] = gh - 24;
    x0[3] = gw - 1, y0[3] = 0, dx[3] = 0, dy[3] = 1, len[3] = gh - 24;
    for (i = 0; i < 4; i++)
        ri[i] = rd(nm[i], x0[i], y0[i], dx[i] ? len[i] : 1, dy[i] ? len[i] : 1);
    fr_end();
    for (i = 0; i < 4; i++) {
        n = 0;
        for (k = 0; k < len[i]; k++)
            n += lit(pxp(ri[i], x0[i] + k * dx[i], y0[i] + k * dy[i]));
        rec("res", "sub=sides read=%s lit=%i of=%i first=%H last=%H", nm[i], n, len[i],
            pxp(ri[i], x0[i], y0[i]), 3u,
            pxp(ri[i], x0[i] + (len[i] - 1) * dx[i], y0[i] + (len[i] - 1) * dy[i]), 3u);
    }
}

static void clip_guard(float D)
{
    int r1, r2, r3;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    colk(2);
    P_glBegin(GL_TRIANGLES);
    P_glVertex2f((float)(gw / 2), 300.0f);
    P_glVertex2f((float)(gw / 2) - D, 300.0f - D);
    P_glVertex2f((float)(gw / 2) + D, 300.0f - D);
    P_glEnd();
    colk(0);
    quad(-D, -D, 200.0f, 150.0f);
    colk(1);
    quad((float)(gw - 200), -D, (float)gw + D, 150.0f);
    r1 = rd("row75", 0, 75, gw, 1);
    r2 = rd("row250", 0, 250, gw, 1);
    r3 = rd("col100", 100, 0, 1, 320);
    fr_end();
    rec("res", "sub=guard d=%f row75=%L row250=%L col100=%L", (double)D,
        rle(g_rl1, sizeof g_rl1, r1, 0, 75, 1, 0, gw), rle(g_rl2, sizeof g_rl2, r2, 0, 250, 1, 0, gw),
        rle(g_rl3, sizeof g_rl3, r3, 100, 0, 0, 1, 320));
}

static void clip_behind(void)
{
    int r1, r2, r3;
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_SMOOTH);
    P_glBegin(GL_TRIANGLES); /* two vertices in front, one behind the eye */
    colk(0);
    P_glVertex3f(10.0f, 5.0f, -5.0f);
    colk(1);
    P_glVertex3f(10.0f, -5.0f, -5.0f);
    colk(2);
    P_glVertex3f(-10.0f, 0.0f, 0.0f);
    P_glEnd();
    r1 = rd("row20", 0, 20, gw, 1);
    r2 = rd("row60", 0, 60, gw, 1);
    r3 = rd("row_mid", 0, gh / 2, gw, 1);
    fr_end();
    rec("res", "sub=behind row20=%L row60=%L row_mid=%L",
        rle(g_rl1, sizeof g_rl1, r1, 0, 20, 1, 0, gw), rle(g_rl2, sizeof g_rl2, r2, 0, 60, 1, 0, gw),
        rle(g_rl3, sizeof g_rl3, r3, 0, gh / 2, 1, 0, gw));
}

static void case_clip(void)
{
    clip_near();
    clip_far();
    clip_polyblend(0.5f);
    clip_polyblend(1.0f);
    clip_sides();
    clip_guard(100.0f);
    clip_guard(1000.0f);
    clip_guard(4000.0f);
    if (o_risky) {
        clip_guard(1e5f);
        clip_guard(1e6f);
    }
    clip_behind();
}

/* ---- depth ---- */

static const float g_dz[7] = { 4.5f, 16.0f, 64.0f, 256.0f, 1024.0f, 2048.0f, 4000.0f };
static const float g_de[4] = { 1e-4f, 1e-3f, 1e-2f, 0.05f };
static const float g_dd[6] = { 1e-5f, 1e-4f, 1.0f / 65536.0f, 1.5f / 65536.0f, 2.0f / 65536.0f,
                               1e-3f };
static const float g_d0[3] = { 0.1f, 0.5f, 0.9f };
static const float g_dq2[4] = { 1.0f, 10.0f, 100.0f, 1000.0f };

/* Quake II's 3D: red at z, then green nearer at z(1 - e), and the other order */
static void depth_pairs(void)
{
    int o, zi, ei, ri;
    char s[8];
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_FLAT);
    P_glEnable(GL_DEPTH_TEST);
    P_glDepthFunc(GL_LESS);
    for (o = 0; o < 2; o++)
        for (zi = 0; zi < 7; zi++)
            for (ei = 0; ei < 4; ei++) {
                float x0 = (float)(8 + 20 * zi), y0 = (float)(8 + 20 * (ei + 4 * o));
                float zf = g_dz[zi], zn = g_dz[zi] * (1.0f - g_de[ei]);
                colk(o ? 1 : 0);
                quad3(x0, y0, x0 + 16.0f, y0 + 16.0f, o ? zn : zf);
                colk(o ? 0 : 1);
                quad3(x0, y0, x0 + 16.0f, y0 + 16.0f, o ? zf : zn);
            }
    ri = rd("pairs", 8, 8, 140, 160);
    fr_end();
    for (o = 0; o < 2; o++)
        for (zi = 0; zi < 7; zi++) {
            for (ei = 0; ei < 4; ei++)
                s[ei] = cl(ri, 16 + 20 * zi, 16 + 20 * (ei + 4 * o));
            s[4] = 0;
            rec("res", "sub=pairs order=%s z=%f eps=%F s=%s", o ? "near_first" : "far_first",
                (double)g_dz[zi], (const unsigned *)g_de, 4u, s);
        }
}

/* the base projection's window depth d (red), then d - delta (green); Quake II's 2D z pairs */
static void depth_ortho(void)
{
    int di, k, ri, rq;
    char s[8];
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    P_glEnable(GL_DEPTH_TEST);
    P_glDepthFunc(GL_LESS);
    for (di = 0; di < 3; di++)
        for (k = 0; k < 6; k++) {
            float x0 = (float)(8 + 20 * k), y0 = (float)(200 + 20 * di);
            colk(0);
            quadd(x0, y0, x0 + 16.0f, y0 + 16.0f, g_d0[di]);
            colk(1);
            quadd(x0, y0, x0 + 16.0f, y0 + 16.0f, g_d0[di] - g_dd[k]);
        }
    proj_q2_2d();
    for (k = 0; k < 4; k++) {
        float x0 = (float)(8 + 20 * k), y0 = (float)(gh - 296);
        colk(0);
        quadz(x0, y0, x0 + 16.0f, y0 + 16.0f, 0.0f);
        colk(1);
        quadz(x0, y0, x0 + 16.0f, y0 + 16.0f, g_dq2[k]);
    }
    ri = rd("ortho", 8, 200, 120, 56);
    rq = rd("q2_2d", 8, 280, 80, 16);
    fr_end();
    for (di = 0; di < 3; di++) {
        for (k = 0; k < 6; k++)
            s[k] = cl(ri, 16 + 20 * k, 208 + 20 * di);
        s[6] = 0;
        rec("res", "sub=ortho d=%f delta=%F s=%s", (double)g_d0[di], (const unsigned *)g_dd, 6u, s);
    }
    for (k = 0; k < 4; k++)
        s[k] = cl(rq, 16 + 20 * k, 288);
    s[4] = 0;
    rec("res", "sub=q2_2d z0=0 dz=%F s=%s", (const unsigned *)g_dq2, 4u, s);
}

static void depth_clears(void)
{
    static const float cv[5] = { 1.0f, 0.5f, 0.25f, 0.75f, 0.0f };
    static const float dq[6] = { 0.1f, 0.3f, 0.45f, 0.55f, 0.7f, 0.9f };
    int c, i, ri;
    char s[8];
    for (c = 0; c < 5; c++) {
        if (c == 1 && !subneed("cleardepth", I_glClearDepth))
            break;
        fr_begin();
        s_dither(0);
        P_glShadeModel(GL_FLAT);
        P_glEnable(GL_DEPTH_TEST);
        if (c) {
            P_glClearDepth((double)cv[c]);
            g_touch |= T_CLEARDEPTH;
            P_glClear(GL_DEPTH_BUFFER_BIT);
        }
        P_glDepthFunc(GL_LESS);
        colk(6);
        for (i = 0; i < 6; i++)
            quadd((float)(8 + 20 * i), 8.0f, (float)(24 + 20 * i), 24.0f, dq[i]);
        ri = rd("clear", 8, 16, 120, 1);
        fr_end();
        for (i = 0; i < 6; i++)
            s[i] = cl(ri, 16 + 20 * i, 16);
        s[6] = 0;
        rec("res", "sub=clear value=%f d=%F s=%s", (double)cv[c], (const unsigned *)dq, 6u, s);
    }
}

static void depth_ranges(void)
{
    int ri, k;
    char s[8];
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_FLAT);
    P_glEnable(GL_DEPTH_TEST);
    for (k = 0; k < 6; k++) {
        float x0 = (float)(8 + 20 * k), y0 = 100.0f, x1 = x0 + 16.0f, y1 = y0 + 16.0f;
        if (k < 2) {
            P_glDepthRange(0.0, 1.0);
            P_glDepthFunc(GL_LEQUAL);
        } else if (k < 4) {
            P_glDepthRange(0.0, 1.0);
            P_glDepthFunc(GL_LEQUAL);
            colk(1);
            quad3(x0, y0, x1, y1, 10.0f); /* the world, near */
            if (k == 2)
                P_glDepthRange(0.0, 0.3); /* Quake II's weapon range */
            colk(0);
            quad3(x0, y0, x1, y1, 50.0f);
            continue;
        } else {
            /* the inverted range needs a buffer that starts at 0: write it with range (0, 0)
             * and the test always passing, then compare with GEQUAL */
            P_glDepthRange(0.0, 0.0);
            P_glDepthFunc(GL_ALWAYS);
            colk(7);
            quad3(x0, y0, x1, y1, 100.0f);
            P_glDepthRange(1.0, 0.0);
            P_glDepthFunc(GL_GEQUAL);
        }
        colk((k & 1) ? 1 : 0);
        quad3(x0, y0, x1, y1, (k & 1) ? 200.0f : 100.0f);
        colk((k & 1) ? 0 : 1);
        quad3(x0, y0, x1, y1, (k & 1) ? 100.0f : 200.0f);
    }
    P_glDepthRange(0.0, 1.0);
    ri = rd("ranges", 8, 108, 120, 1);
    fr_end();
    for (k = 0; k < 6; k++)
        s[k] = cl(ri, 16 + 20 * k, 108);
    s[6] = 0;
    rec("res", "sub=range cells=default_near_first,default_far_first,weapon,weapon_control,"
        "inverted_near_first,inverted_far_first s=%s", s);
    /* Quake II's gl_ztrick: (0, 0.49999) LEQUAL one frame, (1, 0.5) GEQUAL the next, no depth
     * clear between them */
    fr_begin();
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_FLAT);
    P_glEnable(GL_DEPTH_TEST);
    P_glDepthRange(0.0, 0.49999);
    P_glDepthFunc(GL_LEQUAL);
    colk(0);
    quad3(8, 160, 24, 176, 100.0f);
    fr_end();
    fr_begin_colour(0.0f, 0.0f, 0.0f);
    s_dither(0);
    proj_q2_3d();
    P_glShadeModel(GL_FLAT);
    P_glEnable(GL_DEPTH_TEST);
    P_glDepthRange(1.0, 0.5);
    P_glDepthFunc(GL_GEQUAL);
    for (k = 0; k < 2; k++) {
        float x0 = (float)(8 + 20 * k);
        colk(1);
        quad3(x0, 160, x0 + 16.0f, 176, 200.0f);
        colk(2);
        quad3(x0, 160, x0 + 16.0f, 176, 100.0f);
        colk(3);
        quad3(x0, 160, x0 + 16.0f, 176, 300.0f);
    }
    P_glDepthRange(0.0, 1.0);
    ri = rd("ztrick", 8, 168, 40, 1);
    fr_end();
    rec("res", "sub=ztrick cells=over_last_frame,over_cleared s=%s", wline(g_w, ri, 16, 168, 20, 0, 2));
}

static void case_depth(void)
{
    depth_pairs();
    depth_ortho();
    depth_clears();
    depth_ranges();
}

/* ---- clear: each clear form, then a known draw ---- */

static void case_clear(void)
{
    static const char *const fm[6] = { "depth_test_off", "depth_test_on", "color_only",
                                       "scissor_both", "depthmask_false", "colormask" };
    static const float cc[4][3] = { { 0.25f, 0.5f, 0.75f },
                                    { 1.0f / 255.0f, 2.0f / 255.0f, 4.0f / 255.0f },
                                    { 127.5f / 255.0f, 128.5f / 255.0f, 129.5f / 255.0f },
                                    { 1.0f, 0.999f, 0.998f } };
    static const int sx[5] = { 95, 120, 200, 290, 305 };
    char s1[8], s2[8];
    int f, k, ra, rb, ro = -1;
    for (f = 0; f < 6; f++) {
        if (f == 5 && !subneed("colormask", I_glColorMask))
            break;
        fr_begin();
        s_dither(0);
        P_glShadeModel(GL_FLAT);
        P_glEnable(GL_DEPTH_TEST);
        P_glDepthFunc(GL_LESS);
        colk(0);
        quadd(100, 100, 300, 200, 0.2f);
        if (f != 1)
            P_glDisable(GL_DEPTH_TEST);
        if (f == 0 || f == 1) {
            P_glClear(GL_DEPTH_BUFFER_BIT);
        } else if (f == 2) {
            P_glClear(GL_COLOR_BUFFER_BIT);
        } else if (f == 3) {
            P_glEnable(GL_SCISSOR_TEST);
            P_glScissor(150, 120, 100, 60);
            P_glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
            P_glDisable(GL_SCISSOR_TEST);
        } else if (f == 4) {
            P_glDepthMask(GL_FALSE);
            P_glClear(GL_DEPTH_BUFFER_BIT);
            P_glDepthMask(GL_TRUE);
        } else {
            P_glColorMask(GL_FALSE, GL_TRUE, GL_TRUE, GL_TRUE);
            g_touch |= T_CMASK;
            P_glClearColor(0.0f, 0.0f, 1.0f, 0.0f);
            P_glClear(GL_COLOR_BUFFER_BIT);
            P_glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        }
        P_glEnable(GL_DEPTH_TEST);
        P_glDepthFunc(GL_LESS);
        colk(1);
        quadd(100, 100, 300, 200, 0.5f);
        if (f == 3) {
            colk(2);
            quadd(20, 20, 60, 60, 0.05f);
        }
        ra = rd("row150", 90, 150, 220, 1);
        rb = rd("row110", 90, 110, 220, 1);
        if (f == 3)
            ro = rd("outside", 38, 40, 4, 1);
        fr_end();
        for (k = 0; k < 5; k++) {
            s1[k] = cl(ra, sx[k], 150);
            s2[k] = cl(rb, sx[k], 110);
        }
        s1[5] = s2[5] = 0;
        if (f == 3)
            rec("res", "form=%s x=95,120,200,290,305 s150=%s s110=%s outside=%s", fm[f], s1, s2,
                cname(pxp(ro, 40, 40)));
        else
            rec("res", "form=%s x=95,120,200,290,305 s150=%s s110=%s", fm[f], s1, s2);
    }
    for (k = 0; k < 4; k++) {
        fr_begin3(cc[k][0], cc[k][1], cc[k][2]);
        s_dither(0);
        ra = rd("clearcolor", gw / 2 - 2, gh / 2, 4, 1);
        fr_end();
        rec("res", "clearcolor=%F v=%H", (const unsigned *)cc[k], 3u, pxp(ra, gw / 2, gh / 2), 3u);
    }
}

/* ---- depthoff: the depth test off, then a test-on quad behind ---- */

static void case_depthoff(void)
{
    static const char *const nm[4] = { "test_off", "test_off_mask_false", "far_first",
                                       "q2_2d_then_3d" };
    char s[8];
    int k, ri;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    for (k = 0; k < 4; k++) {
        float x0 = (float)(8 + 80 * k), y0 = 100.0f, x1 = x0 + 64.0f, y1 = y0 + 64.0f;
        proj_px();
        if (k == 2) {
            P_glEnable(GL_DEPTH_TEST);
            P_glDepthFunc(GL_LESS);
            colk(2);
            quadd(x0, y0, x1, y1, 0.8f);
        }
        P_glDisable(GL_DEPTH_TEST);
        if (k == 1)
            P_glDepthMask(GL_FALSE);
        if (k == 3) {
            proj_q2_2d();
            colk(3);
            quadz(x0, (float)gh - y1, x1, (float)gh - y0, 0.0f);
            proj_q2_3d();
            P_glEnable(GL_DEPTH_TEST);
            P_glDepthFunc(GL_LEQUAL);
            colk(1);
            quad3(x0, y0, x1, y1, 100.0f);
            P_glDisable(GL_DEPTH_TEST);
            continue;
        }
        colk(0);
        quadd(x0, y0, x1, y1, 0.2f);
        P_glDepthMask(GL_TRUE);
        P_glEnable(GL_DEPTH_TEST);
        P_glDepthFunc(GL_LESS);
        colk(1);
        quadd(x0, y0, x1, y1, 0.6f);
        P_glDisable(GL_DEPTH_TEST);
    }
    ri = rd("cells", 8, 132, 320, 1);
    fr_end();
    for (k = 0; k < 4; k++)
        s[k] = cl(ri, 40 + 80 * k, 132);
    s[4] = 0;
    rec("res", "cells=%L s=%s", "test_off,test_off_mask_false,far_first,q2_2d_then_3d", s);
    for (k = 0; k < 4; k++)
        rec("res", "sub=%s got=%s", nm[k], cname(pxp(ri, 40 + 80 * k, 132)));
}

/* ---- polyoffset ---- */

static const float g_po[12][2] = { { 0, 0 },  { 0, 1 },  { 0, -1 },  { 0, 4 },
                                   { 0, -4 }, { 0, 16 }, { 0, -16 }, { 1, 0 },
                                   { -1, 0 }, { -1, -1 }, { -1, -4 }, { 1, 4 } };

static void po_count(int ri, int x0, int y0, int w, int h, int *green, int *n)
{
    int x, y;
    *green = 0;
    *n = 0;
    for (y = y0; y < y0 + h; y++)
        for (x = x0; x < x0 + w; x++) {
            const unsigned char *p = pxp(ri, x, y);
            if (lit(p)) {
                (*n)++;
                if (cidx(p) == 2)
                    (*green)++;
            }
        }
}

static void case_polyoffset(void)
{
    int fr, i, ri, g, n;
    if (!need(1, I_glPolygonOffset))
        return;
    for (fr = 0; fr < 2; fr++) {
        fr_begin();
        s_dither(0);
        P_glShadeModel(GL_FLAT);
        if (fr)
            proj_q2_3d();
        P_glEnable(GL_DEPTH_TEST);
        P_glDepthFunc(GL_LESS);
        for (i = 0; i < 12; i++) {
            float x0 = (float)(8 + 20 * i), x1 = x0 + 16.0f;
            int k;
            for (k = 0; k < 2; k++) {
                if (k) {
                    P_glEnable(GL_POLYGON_OFFSET_FILL);
                    P_glPolygonOffset(g_po[i][0], g_po[i][1]);
                    g_touch |= T_POFF;
                }
                colk(k ? 1 : 0);
                if (fr) { /* a floor patch at Z = -40 from X = 100 to 120 */
                    P_glBegin(GL_QUADS);
                    P_glVertex3f(100.0f, -100.0f * (2.0f * x0 / (float)gw - 1.0f), -40.0f);
                    P_glVertex3f(100.0f, -100.0f * (2.0f * x1 / (float)gw - 1.0f), -40.0f);
                    P_glVertex3f(120.0f, -120.0f * (2.0f * x1 / (float)gw - 1.0f), -40.0f);
                    P_glVertex3f(120.0f, -120.0f * (2.0f * x0 / (float)gw - 1.0f), -40.0f);
                    P_glEnd();
                } else {
                    quadd(x0, 8.0f, x1, 24.0f, 0.5f);
                }
                P_glDisable(GL_POLYGON_OFFSET_FILL);
            }
        }
        P_glPolygonOffset(0.0f, 0.0f);
        ri = fr ? rd("sloped", 8, 100, 240, 40) : rd("flat", 8, 8, 240, 16);
        fr_end();
        for (i = 0; i < 12; i++) {
            if (fr)
                po_count(ri, 8 + 20 * i, 100, 16, 40, &g, &n);
            else
                po_count(ri, 8 + 20 * i, 8, 16, 16, &g, &n);
            rec("res", "frame=%s factor=%f units=%f green=%i of=%i", fr ? "sloped" : "flat",
                (double)g_po[i][0], (double)g_po[i][1], g, n);
        }
    }
}
