/* SPDX-License-Identifier: MIT */
/*
 * case_tex.c - texture cases: the texture environment and the texture units, formats,
 * palettes, mipmaps, texture coordinates, big textures and upload order.
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence. Included by mglprobe.c.
 *
 * The Voodoo 2's textures cannot be read back, so every case draws textured quads and reads
 * the frame buffer. That buffer has 5-6-5 bits, so the texel values are chosen to survive
 * it: replicated 5- and 6-bit codes, which the top bits of a read pixel give back whatever
 * the driver's 8-bit expansion. Dither is off unless a case says otherwise. Every texture
 * that has no mipmaps gets a minification filter without them; the default filter would
 * make it incomplete, and OpenGL then draws as if texturing were off.
 */

/* ---- helpers ---- */

/* a texture image buffer: rows padded to the unpack alignment of 4, all zero */
static unsigned tstride(int w, int bpp)
{
    return ((unsigned)(w * bpp) + 3u) & ~3u;
}

static unsigned char *tbuf(int w, int h, int bpp)
{
    unsigned n = tstride(w, bpp) * (unsigned)h;
    unsigned char *p = (unsigned char *)ar_alloc(&g_car, n ? n : 4u);
    memset(p, 0, n);
    return p;
}

static unsigned char *tpix(unsigned char *b, int w, int bpp, int x, int y)
{
    return b + tstride(w, bpp) * (unsigned)y + (unsigned)(x * bpp);
}

/* every texel set to the bpp bytes at v */
static unsigned char *tfill(int w, int h, int bpp, const unsigned char *v)
{
    unsigned char *b = tbuf(w, h, bpp);
    int x, y, k;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++)
            for (k = 0; k < bpp; k++)
                tpix(b, w, bpp, x, y)[k] = v[k];
    return b;
}

static void tq(float x0, float y0, float x1, float y1)
{
    quadt(x0, y0, x1, y1, 0.0f, 0.0f, 1.0f, 1.0f);
}

static void tex_use(GLuint id, GLenum mode)
{
    P_glEnable(GL_TEXTURE_2D);
    tex_bind(id);
    s_texenv(mode);
}

/* an upload with filters and wraps, for textures without mipmaps */
static void tex_up(GLuint id, GLint ifmt, int w, int h, GLenum fmt, const void *data, int bpp,
                   GLenum filter, GLenum wrap)
{
    tex_img(id, 0, ifmt, w, h, fmt, data, bpp);
    tex_par(filter, filter, wrap, wrap);
}

/* the 5-6-5 code of a read pixel */
static unsigned code565(const unsigned char *p)
{
    return ((unsigned)(p[0] >> 3) << 11) | ((unsigned)(p[1] >> 2) << 5) | (unsigned)(p[2] >> 3);
}

/* the two-unit texture coordinate of SGIS multitexture */
static void mtc(float s, float t)
{
    P_glMTexCoord2fSGIS(GL_TEXTURE0_SGIS, s, t);
    P_glMTexCoord2fSGIS(GL_TEXTURE1_SGIS, s, t);
}

static void mquad(float x0, float y0, float x1, float y1)
{
    P_glBegin(GL_QUADS);
    mtc(0.0f, 0.0f);
    P_glVertex2f(x0, y0);
    mtc(1.0f, 0.0f);
    P_glVertex2f(x1, y0);
    mtc(1.0f, 1.0f);
    P_glVertex2f(x1, y1);
    mtc(0.0f, 1.0f);
    P_glVertex2f(x0, y1);
    P_glEnd();
}

/* the shared palette from 256 RGB entries; 0 if glColorTableEXT is missing */
static int pal_shared(const unsigned char *rgb)
{
    if (!have(I_glColorTableEXT))
        return 0;
    P_glEnable(GL_SHARED_TEXTURE_PALETTE_EXT);
    g_touch |= T_SHPAL;
    P_glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGB, 256, GL_RGB, GL_UNSIGNED_BYTE, rgb);
    chk("colortable-shared");
    return 1;
}

static const unsigned char k_red[4] = { 255, 0, 0, 255 }, k_green[4] = { 0, 255, 0, 255 },
                           k_blue[4] = { 0, 0, 255, 255 }, k_white[4] = { 255, 255, 255, 255 },
                           k_yellow[4] = { 255, 255, 0, 255 }, k_cyan[4] = { 0, 255, 255, 255 },
                           k_magenta[4] = { 255, 0, 255, 255 }, k_grey[4] = { 128, 128, 128, 255 };

/* ---- texenv: each base format under each mode, and the two-unit combinations ---- */

typedef struct tf {
    const char *name;
    GLint ifmt;
    GLenum fmt;
    int bpp;
    unsigned char v[4];
} tf;

static const tf g_tenv[7] = {
    { "c3", 3, GL_RGB, 3, { 192, 128, 64, 0 } },
    { "c4", 4, GL_RGBA, 4, { 192, 128, 64, 128 } },
    { "lum", GL_LUMINANCE, GL_LUMINANCE, 1, { 160, 0, 0, 0 } },
    { "lumalpha", GL_LUMINANCE_ALPHA, GL_LUMINANCE_ALPHA, 2, { 160, 96, 0, 0 } },
    { "alpha", GL_ALPHA, GL_ALPHA, 1, { 96, 0, 0, 0 } },
    { "intensity", GL_INTENSITY, GL_LUMINANCE, 1, { 160, 0, 0, 0 } },
    { "pal8", GL_COLOR_INDEX8_EXT, GL_COLOR_INDEX, 1, { 7, 0, 0, 0 } },
};

static void case_texenv(void)
{
    static const GLenum mode[4] = { GL_REPLACE, GL_MODULATE, GL_DECAL, GL_BLEND };
    static const GLfloat envc[4] = { 0.25f, 0.5f, 1.0f, 0.5f };
    static const GLenum cm[6][2] = { { GL_REPLACE, GL_MODULATE }, { GL_MODULATE, GL_MODULATE },
                                     { GL_REPLACE, GL_REPLACE },  { GL_MODULATE, GL_REPLACE },
                                     { GL_DECAL, GL_MODULATE },   { GL_MODULATE, GL_DECAL } };
    static const unsigned char t0[3] = { 192, 128, 64 }, t1[3] = { 128, 192, 255 };
    unsigned char pal[768];
    int f, m, v, ri, k, ok[7];
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    memset(pal, 0, sizeof pal);
    pal[21] = 192;
    pal[22] = 128;
    pal[23] = 64;
    for (f = 0; f < 7; f++) {
        ok[f] = f < 6 || (subneed("pal8", I_glColorTableEXT) && pal_shared(pal));
        if (ok[f])
            tex_up((GLuint)(1 + f), g_tenv[f].ifmt, 8, 8, g_tenv[f].fmt,
                   tfill(8, 8, g_tenv[f].bpp, g_tenv[f].v), g_tenv[f].bpp, GL_NEAREST, GL_REPEAT);
    }
    if (subneed("envcolor", I_glTexEnvfv)) {
        P_glTexEnvfv(GL_TEXTURE_ENV, GL_TEXTURE_ENV_COLOR, envc);
        g_touch |= T_ENVCOL;
    }
    for (f = 0; f < 7; f++)
        for (m = 0; m < 4; m++)
            for (v = 0; v < 3; v++) {
                float x0 = (float)(8 + 20 * f), y0 = (float)(8 + 20 * (3 * m + v));
                if (!ok[f])
                    continue;
                if (v == 2) {
                    col3(1.0f, 1.0f, 1.0f);
                    quad(x0, y0, x0 + 16.0f, y0 + 16.0f);
                }
                tex_use((GLuint)(1 + f), mode[m]);
                if (v) {
                    P_glEnable(GL_BLEND);
                    P_glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
                }
                P_glColor4f(0.5f, 1.0f, 0.25f, 0.75f);
                tq(x0, y0, x0 + 16.0f, y0 + 16.0f);
                P_glDisable(GL_BLEND);
                P_glDisable(GL_TEXTURE_2D);
            }
    ri = rd("cells", 8, 8, 140, 240);
    fr_end();
    rec("in", "fragment=f:3f000000,f:3f800000,f:3e800000,f:3f400000 envcolor=%F",
        (const unsigned *)envc, 4u);
    for (f = 0; f < 7; f++)
        for (m = 0; m < 4; m++) {
            unsigned char o[9];
            if (!ok[f])
                continue;
            for (v = 0; v < 3; v++)
                memcpy(o + 3 * v, pxp(ri, 16 + 20 * f, 16 + 20 * (3 * m + v)), 3);
            rec("res", "fmt=%s ifmt=%x texel=%H mode=%e plain=%H black=%H white=%H",
                g_tenv[f].name, (unsigned)g_tenv[f].ifmt, g_tenv[f].v, (unsigned)g_tenv[f].bpp,
                mode[m], o, 3u, o + 3, 3u, o + 6, 3u);
        }
    if (!subneed("sgis", I_glSelectTextureSGIS) || !subneed("sgis", I_glMTexCoord2fSGIS))
        return;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    tex_up(20, 3, 8, 8, GL_RGB, tfill(8, 8, 3, t0), 3, GL_NEAREST, GL_REPEAT);
    tex_up(21, 3, 8, 8, GL_RGB, tfill(8, 8, 3, t1), 3, GL_NEAREST, GL_REPEAT);
    for (k = 0; k < 6; k++) {
        float x0 = (float)(8 + 20 * k);
        s_unit(0);
        tex_use(20, cm[k][0]);
        s_unit(1);
        tex_use(21, cm[k][1]);
        P_glColor4f(0.5f, 1.0f, 0.25f, 0.75f);
        mquad(x0, 260.0f, x0 + 16.0f, 276.0f);
        P_glDisable(GL_TEXTURE_2D);
        s_unit(0);
        P_glDisable(GL_TEXTURE_2D);
    }
    ri = rd("sgis", 8, 268, 120, 1);
    fr_end();
    for (k = 0; k < 6; k++)
        rec("res", "units=2 t0=%H t1=%H env0=%e env1=%e v=%H", t0, 3u, t1, 3u, cm[k][0],
            cm[k][1], pxp(ri, 16 + 20 * k, 268), 3u);
}

/* ---- texunit_off: GL_TEXTURE_2D on and off per unit ---- */

static void case_texunit_off(void)
{
    static const unsigned char t0[3] = { 255, 128, 0 }, t1[3] = { 128, 128, 255 };
    int k, ri;
    if (!need(2, I_glSelectTextureSGIS, I_glMTexCoord2fSGIS))
        return;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    tex_up(30, 3, 8, 8, GL_RGB, tfill(8, 8, 3, t0), 3, GL_NEAREST, GL_REPEAT);
    tex_up(31, 3, 8, 8, GL_RGB, tfill(8, 8, 3, t1), 3, GL_NEAREST, GL_REPEAT);
    for (k = 0; k < 8; k++) {
        float x0 = (float)(8 + 20 * k);
        s_unit(1);
        tex_use(31, GL_MODULATE);
        if (!((k >> 1) & 1))
            P_glDisable(GL_TEXTURE_2D);
        s_unit(0);
        tex_use(30, (k >> 2) ? GL_REPLACE : GL_MODULATE);
        if (!(k & 1))
            P_glDisable(GL_TEXTURE_2D);
        col3(0.5f, 1.0f, 1.0f);
        mquad(x0, 8.0f, x0 + 16.0f, 24.0f);
    }
    s_unit(1);
    P_glDisable(GL_TEXTURE_2D);
    s_unit(0);
    P_glDisable(GL_TEXTURE_2D);
    ri = rd("cells", 8, 16, 160, 1);
    fr_end();
    for (k = 0; k < 8; k++)
        rec("res", "unit0=%i unit1=%i env0=%e fragment=h:80ffff t0=%H t1=%H v=%H", k & 1,
            (k >> 1) & 1, (k >> 2) ? GL_REPLACE : GL_MODULATE, t0, 3u, t1, 3u,
            pxp(ri, 16 + 20 * k, 16), 3u);
}

/* ---- fmt_ramp: 8-bit ramps through every internal format ---- */

typedef struct rfmt {
    const char *name;
    GLint ifmt;
    int dither;
} rfmt;

static const rfmt g_rfmt[23] = {
    { "c3", 3, 0 },           { "c4", 4, 0 },
    { "rgb", GL_RGB, 0 },     { "rgba", GL_RGBA, 0 },
    { "rgb8", GL_RGB8, 0 },   { "rgba8", GL_RGBA8, 0 },
    { "rgb5", GL_RGB5, 0 },   { "rgb4", GL_RGB4, 0 },
    { "r3g3b2", GL_R3_G3_B2, 0 }, { "rgba4", GL_RGBA4, 0 },
    { "rgb5a1", GL_RGB5_A1, 0 }, { "rgba2", GL_RGBA2, 0 },
    { "c1", 1, 0 },           { "c2", 2, 0 },
    { "lum", GL_LUMINANCE, 0 }, { "lum8", GL_LUMINANCE8, 0 },
    { "lum4", GL_LUMINANCE4, 0 }, { "alpha", GL_ALPHA, 0 },
    { "alpha8", GL_ALPHA8, 0 }, { "int8", GL_INTENSITY8, 0 },
    { "la8", GL_LUMINANCE8_ALPHA8, 0 }, { "c3_dither", 3, 1 },
    { "c4_dither", 4, 1 },
};

/* 256 x 32 RGBA: rows 0-7 a red ramp, 8-15 green, 16-23 blue, 24-31 white with an alpha ramp */
static unsigned char *ramp_band(void)
{
    unsigned char *b = tbuf(256, 32, 4);
    int u, y;
    for (y = 0; y < 32; y++)
        for (u = 0; u < 256; u++) {
            unsigned char *p = tpix(b, 256, 4, u, y);
            int band = y >> 3;
            p[0] = (unsigned char)(band == 0 ? u : band == 3 ? 255 : 0);
            p[1] = (unsigned char)(band == 1 ? u : band == 3 ? 255 : 0);
            p[2] = (unsigned char)(band == 2 ? u : band == 3 ? 255 : 0);
            p[3] = (unsigned char)(band == 3 ? u : 255);
        }
    return b;
}

static void case_fmt_ramp(void)
{
    static const char *const bn[4] = { "r", "g", "b", "a" };
    unsigned char *band = ramp_band(), *v = (unsigned char *)ar_alloc(&g_car, 768);
    int fr, j, k, u, ri[12];
    rec("in", "band=256,32 rows=r0-7,g8-15,b16-23,a24-31 drawn=512,32 env=replace "
        "blend=src_alpha,one_minus_src_alpha over=black sample=odd_pixels");
    for (fr = 0; fr < 2; fr++) {
        int n = fr ? 11 : 12;
        fr_begin();
        P_glShadeModel(GL_FLAT);
        for (j = 0; j < n; j++) {
            const rfmt *f = &g_rfmt[12 * fr + j];
            float y0 = (float)(8 + 36 * j);
            s_dither(f->dither);
            tex_up((GLuint)(40 + 12 * fr + j), f->ifmt, 256, 32, GL_RGBA, band, 4, GL_NEAREST,
                   GL_REPEAT);
            tex_use((GLuint)(40 + 12 * fr + j), GL_REPLACE);
            P_glEnable(GL_BLEND);
            P_glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
            tq(8.0f, y0, 520.0f, y0 + 32.0f);
            P_glDisable(GL_BLEND);
            P_glDisable(GL_TEXTURE_2D);
            ri[j] = rd(f->name, 8, (int)y0, 512, 32);
        }
        fr_end();
        for (j = 0; j < n; j++) {
            const rfmt *f = &g_rfmt[12 * fr + j];
            for (k = 0; k < 4; k++) {
                for (u = 0; u < 256; u++)
                    memcpy(v + 3 * u, pxp(ri[j], 9 + 2 * u, 8 + 36 * j + 8 * k + 4), 3);
                rec("res", "fmt=%s ifmt=%x dither=%i band=%s v=%H", f->name, (unsigned)f->ifmt,
                    f->dither, bn[k], v, 768u);
            }
        }
    }
}

/* ---- fmt_codes: every 16-bit code of the 5-6-5, 4-4-4-4 and 1-5-5-5 layouts ---- */

typedef struct cfmt {
    const char *name;
    GLint ifmt;
    int layout; /* 0: 5-6-5, 1: 4-4-4-4, 2: 1-5-5-5 */
} cfmt;

static const cfmt g_cfmt[5] = { { "c3_565", 3, 0 },
                                { "rgb5_565", GL_RGB5, 0 },
                                { "c4_4444", 4, 1 },
                                { "rgba4_4444", GL_RGBA4, 1 },
                                { "rgb5a1_1555", GL_RGB5_A1, 2 } };

/* texel (u, v) holds code v * 256 + u in the layout's bits, each field replicated to 8 */
static unsigned char *code_tex(int layout)
{
    int bpp = layout ? 4 : 3, u, v;
    unsigned char *b = tbuf(256, 256, bpp);
    for (v = 0; v < 256; v++)
        for (u = 0; u < 256; u++) {
            unsigned c = (unsigned)(v * 256 + u);
            unsigned char *p = tpix(b, 256, bpp, u, v);
            if (layout == 0) {
                p[0] = (unsigned char)rep5((int)(c >> 11));
                p[1] = (unsigned char)rep6((int)((c >> 5) & 63u));
                p[2] = (unsigned char)rep5((int)(c & 31u));
            } else if (layout == 1) {
                p[0] = (unsigned char)rep4((int)((c >> 8) & 15u));
                p[1] = (unsigned char)rep4((int)((c >> 4) & 15u));
                p[2] = (unsigned char)rep4((int)(c & 15u));
                p[3] = (unsigned char)rep4((int)(c >> 12));
            } else {
                p[0] = (unsigned char)rep5((int)((c >> 10) & 31u));
                p[1] = (unsigned char)rep5((int)((c >> 5) & 31u));
                p[2] = (unsigned char)rep5((int)(c & 31u));
                p[3] = (unsigned char)((c >> 15) ? 255 : 0);
            }
        }
    return b;
}

/* the part of code c a read pixel can show: colour fields, or (alpha 1) the alpha field */
static int code_ok(int layout, int alpha, unsigned c, const unsigned char *p, unsigned *got,
                   unsigned *want)
{
    if (layout == 0) {
        *got = code565(p);
        *want = c;
    } else if (layout == 1 && !alpha) {
        *got = ((unsigned)(p[0] >> 4) << 8) | ((unsigned)(p[1] >> 4) << 4) | (unsigned)(p[2] >> 4);
        *want = c & 0xfffu;
    } else if (layout == 1) {
        *got = (unsigned)(p[0] >> 4);
        *want = c >> 12;
    } else if (!alpha) {
        *got = ((unsigned)(p[0] >> 3) << 10) | ((unsigned)(p[1] >> 3) << 5) | (unsigned)(p[2] >> 3);
        *want = c & 0x7fffu;
    } else {
        *got = p[0] >= 128;
        *want = c >> 15;
    }
    return *got == *want;
}

static void case_fmt_codes(void)
{
    int f, alpha;
    rec("in", "tex=256,256 code=v256_plus_u scale=1 at=8,8 env=replace filter=nearest dither=0");
    for (f = 0; f < 5; f++)
        for (alpha = 0; alpha < 2; alpha++) {
            const cfmt *cf = &g_cfmt[f];
            unsigned char *b;
            unsigned got = 0, want = 0, bg = 0, bw = 0;
            int ri, u, v, match = 0, bu = -1, bv = -1;
            if (alpha && !cf->layout)
                continue;
            b = code_tex(cf->layout);
            if (alpha)
                fr_begin3(1.0f, 1.0f, 1.0f);
            else
                fr_begin();
            s_dither(0);
            tex_up((GLuint)(50 + f), cf->ifmt, 256, 256, cf->layout ? GL_RGBA : GL_RGB, b,
                   cf->layout ? 4 : 3, GL_NEAREST, GL_REPEAT);
            tex_use((GLuint)(50 + f), GL_REPLACE);
            if (alpha) {
                P_glEnable(GL_BLEND);
                P_glBlendFunc(GL_ZERO, GL_SRC_ALPHA);
            }
            tq(8.0f, 8.0f, 264.0f, 264.0f);
            P_glDisable(GL_BLEND);
            P_glDisable(GL_TEXTURE_2D);
            ri = rd(cf->name, 8, 8, 256, 256);
            fr_end();
            for (v = 0; v < 256; v++)
                for (u = 0; u < 256; u++) {
                    unsigned g, w;
                    if (code_ok(cf->layout, alpha, (unsigned)(v * 256 + u), pxp(ri, 8 + u, 8 + v),
                                &g, &w))
                        match++;
                    else if (bu < 0) {
                        bu = u;
                        bv = v;
                        bg = g;
                        bw = w;
                    }
                }
            got = bg;
            want = bw;
            rec("res", "fmt=%s ifmt=%x part=%s match=%i of=65536 first_bad=%i,%i got=%x want=%x",
                cf->name, (unsigned)cf->ifmt, alpha ? "alpha" : "colour", match, bu, bv, got,
                want);
            g_car.used = 0; /* the next format's texture reuses the case arena */
        }
}

/* ---- pal_tex: which palette an index texture uses ---- */

/* palette k: entry i is R5 = i >> 3, G6 = (i & 7) << 3 | k, B5 = 4k, so a pixel names both */
static void pal_make(unsigned char *rgb, int k)
{
    int i;
    for (i = 0; i < 256; i++) {
        rgb[3 * i] = (unsigned char)rep5(i >> 3);
        rgb[3 * i + 1] = (unsigned char)rep6(((i & 7) << 3) | k);
        rgb[3 * i + 2] = (unsigned char)rep5(4 * k);
    }
}

static void pal_cell(int c)
{
    float x0 = (float)(8 + 136 * (c & 3)), y0 = (float)(8 + 136 * (c >> 2));
    tq(x0, y0, x0 + 128.0f, y0 + 128.0f);
}

static void case_pal_tex(void)
{
    static const char *const sn[7] = { "shared", "per_texture", "shared_wins", "change_before",
                                       "change_after", "set_global_3dfx", "rgba_palette" };
    static const int wk[7] = { 1, 2, 4, 1, 5, 6, 7 };
    /* g's level: rows (11,22) and (33,44) packed tightly, and (55,66) where row 1 starts
       under GL 1.1's unpack alignment of 4 */
    static const unsigned char tight[8] = { 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88 };
    unsigned char idx[256], pal[768], pal4[1024];
    GLuint g3[256];
    int i, c, ri, hct = have(I_glColorTableEXT), h3 = have(I_gl3DfxSetPaletteEXT), ran[8];
    if (!hct && !h3) {
        need(1, I_glColorTableEXT);
        return;
    }
    for (i = 0; i < 256; i++)
        idx[i] = (unsigned char)i;
    for (c = 0; c < 8; c++)
        ran[c] = 0;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    tex_up(60, GL_COLOR_INDEX8_EXT, 16, 16, GL_COLOR_INDEX, idx, 1, GL_NEAREST, GL_REPEAT);
    tex_up(61, GL_COLOR_INDEX8_EXT, 16, 16, GL_COLOR_INDEX, idx, 1, GL_NEAREST, GL_REPEAT);
    tex_up(62, GL_COLOR_INDEX8_EXT, 16, 16, GL_COLOR_INDEX, idx, 1, GL_NEAREST, GL_REPEAT);
    if (hct) {
        pal_make(pal, 1); /* a: the shared palette */
        pal_shared(pal);
        tex_use(60, GL_REPLACE);
        pal_cell(0);
        ran[0] = 1;
        P_glDisable(GL_SHARED_TEXTURE_PALETTE_EXT); /* b: a palette of the texture's own */
        tex_bind(61);
        pal_make(pal, 2);
        P_glColorTableEXT(GL_TEXTURE_2D, GL_RGB, 256, GL_RGB, GL_UNSIGNED_BYTE, pal);
        chk("colortable-texture");
        tex_use(61, GL_REPLACE);
        pal_cell(1);
        ran[1] = 1;
        tex_bind(62); /* c: a texture palette and the shared one, the shared enabled */
        pal_make(pal, 3);
        P_glColorTableEXT(GL_TEXTURE_2D, GL_RGB, 256, GL_RGB, GL_UNSIGNED_BYTE, pal);
        pal_make(pal, 4);
        pal_shared(pal);
        tex_use(62, GL_REPLACE);
        pal_cell(2);
        ran[2] = 1;
        pal_make(pal, 1); /* d: the shared palette changed between two draws */
        pal_shared(pal);
        tex_use(60, GL_REPLACE);
        pal_cell(3);
        pal_make(pal, 5);
        pal_shared(pal);
        pal_cell(4);
        ran[3] = ran[4] = 1;
    }
    if (h3) { /* e: Quake II's other path, entries as 0xAARRGGBB */
        pal_make(pal, 6);
        for (i = 0; i < 256; i++)
            g3[i] = 0xff000000u | ((GLuint)pal[3 * i] << 16) | ((GLuint)pal[3 * i + 1] << 8) |
                    (GLuint)pal[3 * i + 2];
        P_glEnable(GL_SHARED_TEXTURE_PALETTE_EXT);
        g_touch |= T_SHPAL;
        P_gl3DfxSetPaletteEXT(g3);
        chk("set-palette-3dfx");
        tex_use(60, GL_REPLACE);
        pal_cell(5);
        ran[5] = 1;
    }
    if (hct) { /* f: an RGBA palette whose odd entries have alpha 0, under the alpha test */
        pal_make(pal, 7);
        for (i = 0; i < 256; i++) {
            memcpy(pal4 + 4 * i, pal + 3 * i, 3);
            pal4[4 * i + 3] = (unsigned char)((i & 1) ? 0 : 255);
        }
        P_glEnable(GL_SHARED_TEXTURE_PALETTE_EXT);
        P_glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGBA, 256, GL_RGBA, GL_UNSIGNED_BYTE,
                          pal4);
        chk("colortable-rgba");
        tex_use(60, GL_REPLACE);
        P_glEnable(GL_ALPHA_TEST);
        P_glAlphaFunc(GL_GREATER, 0.5f);
        pal_cell(6);
        P_glDisable(GL_ALPHA_TEST);
        ran[6] = 1;
    }
    if (hct) { /* g: a 2x2 level of 1-byte texels packed tightly, as Quake II and Hexen II send
                  every paletted mip level, with no glPixelStorei. GL 1.1 reads its row 1 at
                  byte 4 (GL_UNPACK_ALIGNMENT 4), a tight reader at byte 2 (Q9) */
        pal_make(pal, 1);
        pal_shared(pal);
        tex_up(63, GL_COLOR_INDEX8_EXT, 2, 2, GL_COLOR_INDEX, tight, 1, GL_NEAREST, GL_REPEAT);
        tex_use(63, GL_REPLACE);
        pal_cell(7);
        ran[7] = 1;
    }
    P_glDisable(GL_TEXTURE_2D);
    ri = rd("cells", 8, 8, 544, 272);
    fr_end();
    for (c = 0; c < 7; c++) {
        unsigned hist[8];
        int im = 0, bm = 0, black = 0, x0 = 8 + 136 * (c & 3), y0 = 8 + 136 * (c >> 2);
        if (!ran[c]) {
            rec("skip", "sub=%s why=missing", sn[c]);
            continue;
        }
        memset(hist, 0, sizeof hist);
        for (i = 0; i < 256; i++) {
            const unsigned char *p = pxp(ri, x0 + 8 * (i & 15) + 4, y0 + 8 * (i >> 4) + 4);
            unsigned r5 = p[0] >> 3, g6 = p[1] >> 2, b5 = p[2] >> 3;
            if (((r5 << 3) | (g6 >> 3)) == (unsigned)i)
                im++;
            hist[g6 & 7]++;
            if (b5 == 4 * (g6 & 7))
                bm++;
            if (p[0] < 8 && p[1] < 8 && p[2] < 8)
                black++;
        }
        rec("res", "sub=%s want_k=%i index_match=%i k_hist=%U b_match=%i black=%i", sn[c], wk[c],
            im, hist, 8u, bm, black);
    }
    if (!ran[7]) {
        rec("skip", "sub=tight_2x2 why=missing");
    } else {
        /* the index each quadrant shows, through palette 1: (0,0) (1,0) (0,1) (1,1) by
           position; row1 says whose bytes the second texel row came from */
        unsigned got[4];
        int q, n_tight = 0, n_align = 0;
        for (q = 0; q < 4; q++) {
            const unsigned char *p = pxp(ri, 416 + 32 + 64 * (q & 1), 144 + 32 + 64 * (q >> 1));
            got[q] = ((unsigned)(p[0] >> 3) << 3) | ((unsigned)(p[1] >> 2) >> 3);
            n_tight += got[q] == 0x33 || got[q] == 0x44;
            n_align += got[q] == 0x55 || got[q] == 0x66;
        }
        rec("res", "sub=tight_2x2 sent=%H got=%U row1=%s", tight, 8u, got, 4u,
            n_tight == 2 && !n_align ? "tight" : n_align == 2 && !n_tight ? "align4" : "other");
    }
}

/* ---- mip_incomplete: what an incomplete mipmap chain draws ---- */

static const unsigned char *const g_mipc[4] = { k_red, k_blue, k_white, k_yellow };

static void mip_lvl(GLuint id, int lvl, GLint ifmt, int size, const unsigned char *c)
{
    tex_img(id, lvl, ifmt, size, size, GL_RGB, tfill(size, size, 3, c), 3);
}

static void mip_chain(GLuint id, int n)
{
    int l;
    for (l = 0; l < n; l++)
        mip_lvl(id, l, 3, 8 >> l, g_mipc[l]);
}

static void case_mip_incomplete(void)
{
    static const char *const sn[7] = { "default_filter_l0_only", "nearest_l0_only",
                                       "missing_1x1", "full_chain", "wrong_level_size",
                                       "mixed_formats", "l0_respecified" };
    int s, ri;
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    for (s = 0; s < 7; s++) {
        GLuint id = (GLuint)(70 + s);
        float x0 = (float)(8 + 72 * s);
        switch (s) {
        case 0:
            mip_chain(id, 1);
            break;
        case 1:
            mip_chain(id, 1);
            tex_par(GL_NEAREST, GL_NEAREST, GL_REPEAT, GL_REPEAT);
            break;
        case 2:
            mip_chain(id, 3);
            break;
        case 3:
        case 6:
            mip_chain(id, 4);
            if (s == 6)
                mip_lvl(id, 0, 3, 16, k_red);
            break;
        case 4:
            mip_chain(id, 4);
            mip_lvl(id, 1, 3, 8, k_blue);
            break;
        default:
            mip_chain(id, 4);
            mip_lvl(id, 1, 4, 4, k_blue);
            break;
        }
        if (s >= 2)
            tex_par(GL_NEAREST_MIPMAP_NEAREST, GL_NEAREST, GL_REPEAT, GL_REPEAT);
        tex_use(id, GL_REPLACE);
        col3(0.0f, 1.0f, 0.0f);
        tq(x0, 8.0f, x0 + 64.0f, 72.0f);
        tq(x0, 80.0f, x0 + 4.0f, 84.0f);
        tq(x0 + 8.0f, 80.0f, x0 + 10.0f, 82.0f);
        tq(x0 + 14.0f, 80.0f, x0 + 15.0f, 81.0f);
        P_glDisable(GL_TEXTURE_2D);
    }
    ri = rd("cells", 8, 8, 504, 77);
    fr_end();
    rec("in", "levels=red,blue,white,yellow fragment=green env=replace quads=64,4,2,1 tex=8,8");
    for (s = 0; s < 7; s++) {
        unsigned char v[12];
        int x0 = 8 + 72 * s;
        memcpy(v, pxp(ri, x0 + 32, 40), 3);
        memcpy(v + 3, pxp(ri, x0 + 2, 82), 3);
        memcpy(v + 6, pxp(ri, x0 + 9, 81), 3);
        memcpy(v + 9, pxp(ri, x0 + 14, 80), 3);
        rec("res", "sub=%s mag=%s min4=%s min2=%s min1=%s v=%H", sn[s], cname(v), cname(v + 3),
            cname(v + 6), cname(v + 9), v, 12u);
    }
}

/* ---- mip_levels: which level each size selects, under each filter ---- */

static const unsigned char *const g_mlc[7] = { k_red, k_green, k_blue, k_yellow, k_cyan,
                                               k_magenta, k_white };

static void case_mip_levels(void)
{
    static const int sa[7] = { 128, 96, 64, 48, 46, 45, 44 };
    static const int sb[12] = { 32, 23, 22, 16, 12, 11, 8, 6, 4, 3, 2, 1 };
    static const GLenum flt[4] = { GL_NEAREST_MIPMAP_NEAREST, GL_LINEAR_MIPMAP_NEAREST,
                                   GL_NEAREST_MIPMAP_LINEAR, GL_LINEAR_MIPMAP_LINEAR };
    unsigned char v[64];
    int f, l, i, x, ra, rb, rn, rc, rs;
    for (l = 0; l < 7; l++)
        mip_lvl(80, l, 3, 64 >> l, g_mlc[l]);
    rec("in", "tex=64,64 levels=red,green,blue,yellow,cyan,magenta,white mag=nearest");
    for (f = 0; f < 4; f++) {
        fr_begin();
        s_dither(0);
        tex_bind(80);
        tex_par(flt[f], GL_NEAREST, GL_REPEAT, GL_REPEAT);
        tex_use(80, GL_REPLACE);
        for (i = 0, x = 8; i < 7; x += sa[i] + 2, i++)
            tq((float)x, 8.0f, (float)(x + sa[i]), (float)(8 + sa[i]));
        for (i = 0, x = 8; i < 12; x += sb[i] + 2, i++)
            tq((float)x, 150.0f, (float)(x + sb[i]), (float)(150 + sb[i]));
        tq(8.0f, 200.0f, 72.0f, 216.0f);
        tq(80.0f, 200.0f, 96.0f, 264.0f);
        P_glDisable(GL_TEXTURE_2D);
        ra = rd("ladder_a", 8, 8, 484, 128);
        rb = rd("ladder_b", 8, 150, 168, 32);
        rn = rd("aniso", 8, 200, 88, 64);
        fr_end();
        for (i = 0, x = 8; i < 7; x += sa[i] + 2, i++)
            memcpy(v + 3 * i, pxp(ra, x + sa[i] / 2, 8 + sa[i] / 2), 3);
        rec("res", "filter=%e ladder=a sizes=%I v=%H", flt[f], (const unsigned *)sa, 7u, v, 21u);
        for (i = 0, x = 8; i < 12; x += sb[i] + 2, i++)
            memcpy(v + 3 * i, pxp(rb, x + sb[i] / 2, 150 + sb[i] / 2), 3);
        rec("res", "filter=%e ladder=b sizes=%I v=%H", flt[f], (const unsigned *)sb, 12u, v, 36u);
        memcpy(v, pxp(rn, 40, 208), 3);
        memcpy(v + 3, pxp(rn, 88, 232), 3);
        rec("res", "filter=%e aniso_a=64,16 aniso_b=16,64 v=%H", flt[f], v, 6u);
        /* a floor under Quake II's projection, one repeat per 32 units */
        fr_begin();
        s_dither(0);
        proj_q2_3d();
        tex_bind(80);
        tex_par(flt[f], GL_NEAREST, GL_REPEAT, GL_REPEAT);
        tex_use(80, GL_REPLACE);
        P_glBegin(GL_QUADS);
        P_glTexCoord2f(0.25f, 0.25f);
        P_glVertex3f(8.0f, 8.0f, -24.0f);
        P_glTexCoord2f(-0.25f, 0.25f);
        P_glVertex3f(8.0f, -8.0f, -24.0f);
        P_glTexCoord2f(-64.0f, 64.0f);
        P_glVertex3f(2048.0f, -2048.0f, -24.0f);
        P_glTexCoord2f(64.0f, 64.0f);
        P_glVertex3f(2048.0f, 2048.0f, -24.0f);
        P_glEnd();
        P_glDisable(GL_TEXTURE_2D);
        rc = rd("floor_centre", gw / 2, 0, 1, gh / 2);
        rs = rd("floor_side", gw / 4, 0, 1, gh / 2);
        fr_end();
        rec("res", "filter=%e floor=centre x=%i s=%L", flt[f], gw / 2,
            rle(g_rl1, sizeof g_rl1, rc, gw / 2, 0, 0, 1, gh / 2));
        rec("res", "filter=%e floor=side x=%i s=%L", flt[f], gw / 4,
            rle(g_rl1, sizeof g_rl1, rs, gw / 4, 0, 0, 1, gh / 2));
    }
}

/* ---- texcoord: scale, offsets, wrap and clamp, read through coded texels ---- */

/* texel (u, v) of a coded texture: R5 = u & 31, G6 = (v & 31) << 1, B5 = u's bits 5-6 at 3-4
 * and v's bits 5-6 at 1-2, so a read pixel gives (u, v) back for u, v < 128 */
static unsigned char *tc_tex(int w, int h, int scale_u, int scale_v)
{
    unsigned char *b = tbuf(w, h, 3);
    int u, v;
    for (v = 0; v < h; v++)
        for (u = 0; u < w; u++) {
            int cu = u * 128 / scale_u, cv = v * 128 / scale_v;
            unsigned char *p = tpix(b, w, 3, u, v);
            p[0] = (unsigned char)rep5(cu & 31);
            p[1] = (unsigned char)rep6((cv & 31) << 1);
            p[2] = (unsigned char)rep5((((cu >> 5) & 3) << 3) | (((cv >> 5) & 3) << 1));
        }
    return b;
}

static void tc_dec(const unsigned char *p, unsigned *u, unsigned *v)
{
    unsigned r5 = p[0] >> 3, g6 = p[1] >> 2, b5 = p[2] >> 3;
    *u = r5 | (((b5 >> 3) & 3u) << 5);
    *v = (g6 >> 1) | (((b5 >> 1) & 3u) << 5);
}

typedef struct tcs {
    const char *name;
    GLuint id;
    int x0, y0, qw, qh;
    float st[4];
} tcs;

static void tc_samples(int ri, const tcs *t, unsigned *u, unsigned *v)
{
    int a, b;
    for (b = 0; b < 8; b++)
        for (a = 0; a < 8; a++)
            tc_dec(pxp(ri, t->x0 + t->qw * (2 * a + 1) / 16, t->y0 + t->qh * (2 * b + 1) / 16),
                   &u[8 * b + a], &v[8 * b + a]);
}

static void case_texcoord(void)
{
    static const tcs t[13] = {
        { "scale", 90, 8, 8, 64, 64, { 0, 0, 1, 1 } },
        { "aspect_64x32", 91, 80, 8, 64, 32, { 0, 0, 1, 1 } },
        { "aspect_32x64", 92, 152, 8, 32, 64, { 0, 0, 1, 1 } },
        { "aspect_64x8", 93, 192, 8, 64, 8, { 0, 0, 1, 1 } },
        { "aspect_8x64", 94, 264, 8, 8, 64, { 0, 0, 1, 1 } },
        { "half_offset", 90, 280, 8, 64, 64, { 0.0078125f, 0.0078125f, 1.0078125f, 1.0078125f } },
        { "repeat_2", 90, 352, 8, 128, 128, { 0, 0, 2, 2 } },
        { "repeat_neg", 90, 8, 150, 64, 64, { -1, -1, 0, 0 } },
        { "repeat_huge", 90, 80, 150, 64, 64, { 100, 100, 101, 101 } },
        { "clamp_s", 95, 152, 150, 64, 64, { -0.5f, 0, 1.5f, 1 } },
        { "clamp_t", 96, 224, 150, 64, 64, { 0, -0.5f, 1, 1.5f } },
        { "clamp_both", 97, 296, 150, 64, 64, { -0.5f, -0.5f, 1.5f, 1.5f } },
        { "repeat_huge_neg", 90, 368, 150, 64, 64, { 1000, -1000, 1001, -999 } },
    };
    static const int ts[5][2] = { { 64, 64 }, { 64, 32 }, { 32, 64 }, { 64, 8 }, { 8, 64 } };
    unsigned u[64], v[64];
    int i, ri, rp;
    fr_begin();
    s_dither(0);
    for (i = 0; i < 5; i++)
        tex_up((GLuint)(90 + i), 3, ts[i][0], ts[i][1], GL_RGB, tc_tex(ts[i][0], ts[i][1], 128, 128),
               3, GL_NEAREST, GL_REPEAT);
    for (i = 0; i < 3; i++) {
        tex_img((GLuint)(95 + i), 0, 3, 64, 64, GL_RGB, tc_tex(64, 64, 128, 128), 3);
        tex_par(GL_NEAREST, GL_NEAREST, i == 1 ? GL_REPEAT : GL_CLAMP, i == 0 ? GL_REPEAT : GL_CLAMP);
    }
    for (i = 0; i < 13; i++) {
        tex_use(t[i].id, GL_REPLACE);
        quadt((float)t[i].x0, (float)t[i].y0, (float)(t[i].x0 + t[i].qw),
              (float)(t[i].y0 + t[i].qh), t[i].st[0], t[i].st[1], t[i].st[2], t[i].st[3]);
    }
    P_glDisable(GL_TEXTURE_2D);
    ri = rd("cells", 8, 8, 472, 208);
    fr_end();
    rec("in", "code_u=r5+b5_bits3-4 code_v=g6_bits1-5+b5_bits1-2 samples=8,8 "
        "sample_at=odd_sixteenths filter=nearest");
    for (i = 0; i < 13; i++) {
        tc_samples(ri, &t[i], u, v);
        rec("res", "sub=%s quad=%r st=%F u=%I v=%I", t[i].name, t[i].x0, t[i].y0, t[i].qw,
            t[i].qh, (const unsigned *)t[i].st, 4u, u, 64u, v, 64u);
    }
    /* perspective: a floor receding from X = 16 to 256, s across it, t along it */
    for (i = 0; i < 2; i++) {
        unsigned ys[16];
        int k;
        if (i && !subneed("hint", I_glHint))
            break;
        fr_begin();
        s_dither(0);
        proj_q2_3d();
        if (i) {
            P_glHint(GL_PERSPECTIVE_CORRECTION_HINT, GL_FASTEST);
            g_touch |= T_HINT;
        }
        tex_use(90, GL_REPLACE);
        P_glBegin(GL_QUADS);
        P_glTexCoord2f(1.0f, 0.0f);
        P_glVertex3f(16.0f, -16.0f, -8.0f);
        P_glTexCoord2f(1.0f, 1.0f);
        P_glVertex3f(256.0f, -16.0f, -8.0f);
        P_glTexCoord2f(0.0f, 1.0f);
        P_glVertex3f(256.0f, 16.0f, -8.0f);
        P_glTexCoord2f(0.0f, 0.0f);
        P_glVertex3f(16.0f, 16.0f, -8.0f);
        P_glEnd();
        P_glDisable(GL_TEXTURE_2D);
        rp = rd("persp", gw / 2 + 3, 80, 1, 152);
        fr_end();
        for (k = 0; k < 16; k++) {
            ys[k] = (unsigned)(84 + 9 * k);
            tc_dec(pxp(rp, gw / 2 + 3, (int)ys[k]), &u[k], &v[k]);
        }
        rec("res", "sub=perspective hint=%s floor=16,256 z=-8 x=%i y=%I u=%I v=%I",
            i ? "fastest" : "default", gw / 2 + 3, ys, 16u, u, 16u, v, 16u);
    }
}

/* ---- tex_big: textures over 256 and over 8:1 (risky) ---- */

static void case_tex_big(void)
{
    static const int sz[6][2] = { { 512, 512 }, { 512, 64 }, { 256, 16 },
                                  { 16, 256 },  { 256, 8 },  { 1024, 1024 } };
    unsigned u[64], v[64];
    int i, ri;
    for (i = 0; i < 6; i++) {
        tcs t;
        int w = sz[i][0], h = sz[i][1];
        g_car.used = 0;
        fr_begin();
        s_dither(0);
        tex_up((GLuint)(110 + i), 3, w, h, GL_RGB, tc_tex(w, h, w, h), 3, GL_NEAREST, GL_REPEAT);
        tex_use((GLuint)(110 + i), GL_REPLACE);
        t.name = "big";
        t.id = (GLuint)(110 + i);
        t.x0 = 8;
        t.y0 = 8;
        t.qw = w >= h ? 256 : 256 * w / h;
        t.qh = h >= w ? 256 : 256 * h / w;
        if (t.qw < 16)
            t.qw = 16;
        if (t.qh < 16)
            t.qh = 16;
        tq(8.0f, 8.0f, (float)(8 + t.qw), (float)(8 + t.qh));
        P_glDisable(GL_TEXTURE_2D);
        ri = rd("big", 8, 8, t.qw, t.qh);
        fr_end();
        tc_samples(ri, &t, u, v);
        rec("res", "sub=big w=%i h=%i quad=%r code=scaled_to_128 u=%I v=%I", w, h, 8, 8, t.qw, t.qh, u,
            64u, v, 64u);
    }
}

/* ---- texorder: a texture changed between two draws ---- */

static void case_texorder(void)
{
    static const char *const sn[6] = { "overwrite", "big_then_sub", "lightmap_sub",
                                       "respecify_size", "delete_reuse", "partial_sub" };
    unsigned char v[12];
    GLuint del = 105;
    int ri, rb, rp, s, lm = have(I_glSelectTextureSGIS) && have(I_glMTexCoord2fSGIS);
    fr_begin();
    s_dither(0);
    P_glShadeModel(GL_FLAT);
    /* overwrite: red, draw, green with the same size, draw */
    tex_up(100, 3, 8, 8, GL_RGB, tfill(8, 8, 3, k_red), 3, GL_NEAREST, GL_REPEAT);
    tex_use(100, GL_REPLACE);
    tq(8, 8, 40, 40);
    tex_img(100, 0, 3, 8, 8, GL_RGB, tfill(8, 8, 3, k_green), 3);
    tex_use(100, GL_REPLACE);
    tq(48, 8, 80, 40);
    /* a big quad, then a sub-image, then a small quad */
    tex_up(101, 3, 64, 64, GL_RGB, tfill(64, 64, 3, k_red), 3, GL_NEAREST, GL_REPEAT);
    tex_use(101, GL_REPLACE);
    tq(8, 200, 264, 328);
    tex_sub(101, 0, 0, 0, 64, 64, GL_RGB, tfill(64, 64, 3, k_blue), 3);
    tex_use(101, GL_REPLACE);
    tq(300, 200, 308, 208);
    /* Quake II's dynamic lightmap: unit 1's texture changed between two two-unit draws */
    if (lm) {
        tex_up(102, 3, 8, 8, GL_RGB, tfill(8, 8, 3, k_red), 3, GL_NEAREST, GL_REPEAT);
        tex_up(103, 3, 16, 16, GL_RGB, tfill(16, 16, 3, k_white), 3, GL_LINEAR, GL_CLAMP);
        s_unit(0);
        tex_use(102, GL_REPLACE);
        s_unit(1);
        tex_use(103, GL_MODULATE);
        mquad(88, 8, 120, 40);
        tex_sub(103, 0, 0, 0, 16, 16, GL_RGB, tfill(16, 16, 3, k_grey), 3);
        mquad(128, 8, 160, 40);
        P_glDisable(GL_TEXTURE_2D);
        s_unit(0);
        P_glDisable(GL_TEXTURE_2D);
    } else {
        subneed("lightmap_sub", I_glSelectTextureSGIS);
    }
    /* a texture respecified at a new size between draws */
    tex_up(104, 3, 8, 8, GL_RGB, tfill(8, 8, 3, k_yellow), 3, GL_NEAREST, GL_REPEAT);
    tex_use(104, GL_REPLACE);
    tq(168, 8, 200, 40);
    tex_img(104, 0, 3, 16, 16, GL_RGB, tfill(16, 16, 3, k_cyan), 3);
    tex_use(104, GL_REPLACE);
    tq(208, 8, 240, 40);
    /* a texture deleted and its name used again */
    tex_up(105, 3, 8, 8, GL_RGB, tfill(8, 8, 3, k_magenta), 3, GL_NEAREST, GL_REPEAT);
    tex_use(105, GL_REPLACE);
    tq(248, 8, 280, 40);
    P_glDeleteTextures(1, &del);
    tex_up(105, 3, 8, 8, GL_RGB, tfill(8, 8, 3, k_white), 3, GL_NEAREST, GL_REPEAT);
    tex_use(105, GL_REPLACE);
    tq(288, 8, 320, 40);
    /* a sub-rectangle */
    tex_up(106, 3, 16, 16, GL_RGB, tfill(16, 16, 3, k_red), 3, GL_NEAREST, GL_REPEAT);
    tex_sub(106, 0, 4, 4, 8, 8, GL_RGB, tfill(8, 8, 3, k_green), 3);
    tex_use(106, GL_REPLACE);
    tq(330, 8, 394, 72);
    P_glDisable(GL_TEXTURE_2D);
    ri = rd("cells", 8, 24, 312, 1);
    rb = rd("big", 8, 200, 304, 9);
    rp = rd("partial", 330, 8, 64, 64);
    fr_end();
    for (s = 0; s < 5; s++) {
        int xa, xb;
        if (s == 1) {
            memcpy(v, pxp(rb, 136, 204), 3);
            memcpy(v + 3, pxp(rb, 304, 204), 3);
        } else {
            if (s == 2 && !lm)
                continue;
            xa = s == 0 ? 24 : s == 2 ? 104 : s == 3 ? 184 : 264;
            xb = xa + 40;
            memcpy(v, pxp(ri, xa, 24), 3);
            memcpy(v + 3, pxp(ri, xb, 24), 3);
        }
        rec("res", "sub=%s first=%s second=%s v=%H", sn[s], cname(v), cname(v + 3), v, 6u);
    }
    memcpy(v, pxp(rp, 338, 16), 3);
    memcpy(v + 3, pxp(rp, 345, 23), 3);
    memcpy(v + 6, pxp(rp, 346, 24), 3);
    memcpy(v + 9, pxp(rp, 362, 40), 3);
    rec("res", "sub=%s texels=2,3,4,8 got=%s,%s,%s,%s v=%H", sn[5], cname(v), cname(v + 3),
        cname(v + 6), cname(v + 9), v, 12u);
}
