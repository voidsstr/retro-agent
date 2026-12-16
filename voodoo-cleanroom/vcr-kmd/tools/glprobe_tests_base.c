/*
 * glprobe_tests_base.c - the OpenGL 1.1-1.4 pipeline: clears, coverage,
 * shading, depth, alpha test, blending, the texture environments,
 * multitexture, combine, polygon offset, scissor, write masks, destination
 * alpha, stencil, mipmap selection, LOD bias, texgen, compressed and
 * paletted textures.
 *
 * Every test is registered in glprobe.h's table (which says the rules a test
 * keeps). Coordinates are the scene's: (0,0) its bottom-left pixel, y up,
 * object x/y = pixel edges, object z = window depth. A quad from x0 to x1
 * covers pixels x0 .. x1-1 exactly: their centres (x + 1/2) never sit on its
 * edges, so coverage is checked to the pixel.
 */
#include "glprobe.h"

/* the 4x4 RGBA texture of the environment tests: every channel a multiple of
 * 0x11 - exact at 4 and at 8 bits a channel - and every texel different */
static const unsigned char P6[6] = { 0x00, 0x33, 0x66, 0x99, 0xcc, 0xff };

static void tex44(unsigned char *t)
{
    int k;
    for (k = 0; k < 16; k++) {
        t[k * 4 + 0] = P6[k % 6];
        t[k * 4 + 1] = P6[(k + 2) % 6];
        t[k * 4 + 2] = P6[(k * 5 + 1) % 6];
        t[k * 4 + 3] = P6[(k * 7 + 4) % 6];
    }
}

static void to_f(const unsigned char *b, double *f, int n)
{
    int i;
    for (i = 0; i < n; i++)
        f[i] = b[i] / 255.0;
}

/* the pixels of texel (i, j) of an n x n texture stretched over the w x h
 * rect at (x0, y0), one pixel in from the texel's edges, `step` apart (w and
 * h multiples of n) */
#define TEXEL_PIXELS(x0, y0, w, h, n, i, j, step, sx, sy)                                       \
    for (sy = (y0) + (j) * (h) / (n) + 1; sy < (y0) + ((j) + 1) * (h) / (n) - 1; sy += (step))   \
        for (sx = (x0) + (i) * (w) / (n) + 1; sx < (x0) + ((i) + 1) * (w) / (n) - 1; sx += (step))

/* ---- clear -------------------------------------------------------------------------- */
void gpt_clear(void)
{
    int x, y;
    gp_tol(0, 0);
    gp_frame_ex(51 / 255.0f, 102 / 255.0f, 153 / 255.0f, 204 / 255.0f, 0.25, 0x5a);
    gp_grab();
    for (y = 0; y < GP_BB; y++)
        for (x = 0; x < GP_BB; x++)
            gp_check_rgba("clear 336699 alpha cc", x, y, 51, 102, 153, 204);
    if (gp_grab_depth())
        for (y = 1; y < GP_BB; y += 7)
            for (x = 2; x < GP_BB; x += 7)
                gp_check_depth("clear depth 0.25", x, y, 0.25);
    if (gp_grab_stencil())
        for (y = 1; y < GP_BB; y += 7)
            for (x = 2; x < GP_BB; x += 7)
                gp_check_stencil("clear stencil 0x5a", x, y, 0x5a);
    gp_show();
    /* a colour-only clear leaves depth and stencil as they were */
    glClearColor(1.0f, 0.0f, 0.0f, 0.0f);
    glClear(GL_COLOR_BUFFER_BIT);
    gp_grab();
    for (y = 0; y < GP_BB; y++)
        for (x = 0; x < GP_BB; x++)
            gp_check_rgba("colour clear ff0000 alpha 00", x, y, 255, 0, 0, 0);
    if (gp_grab_depth())
        for (y = 3; y < GP_BB; y += 7)
            for (x = 4; x < GP_BB; x += 7)
                gp_check_depth("depth kept by a colour clear", x, y, 0.25);
    if (gp_grab_stencil())
        for (y = 3; y < GP_BB; y += 7)
            for (x = 4; x < GP_BB; x += 7)
                gp_check_stencil("stencil kept by a colour clear", x, y, 0x5a);
    gp_extra(",\"depth_read\":%d,\"stencil_read\":%d", gp.dbits > 0, gp.sbits > 0);
    gp_show();
}

/* ---- flat ----------------------------------------------------------------------------- */
void gpt_flat(void)
{
    static const double tri[3][2] = { { 32, 32 }, { 224, 32 }, { 32, 224 } };
    double w[3], m;
    int x, y, in;
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glShadeModel(GL_FLAT);
    glColor3f(0.0f, 1.0f, 0.0f);
    gp_rect(32, 32, 224, 224, 0.5f);
    gp_grab();
    for (y = 0; y < GP_BB; y++)
        for (x = 0; x < GP_BB; x++) {
            in = x >= 32 && x < 224 && y >= 32 && y < 224;
            gp_check_rgb(in ? "inside the quad [32,224)" : "outside the quad", x, y, 0, in ? 255 : 0, 0);
        }
    gp_show();
    /* flat shading takes the PROVOKING vertex: for independent triangles the
     * last (GL 1.2 table 2.12) - blue here, whatever red and green say */
    gp_frame(0, 0, 0, 0);
    glShadeModel(GL_FLAT);
    glBegin(GL_TRIANGLES);
    glColor3f(1.0f, 0.0f, 0.0f);
    glVertex3f(32, 32, 0.5f);
    glColor3f(0.0f, 1.0f, 0.0f);
    glVertex3f(224, 32, 0.5f);
    glColor3f(0.0f, 0.0f, 1.0f);
    glVertex3f(32, 224, 0.5f);
    glEnd();
    gp_grab();
    for (y = 0; y < GP_BB; y += 2)
        for (x = 0; x < GP_BB; x += 2) {
            m = gpm_bary(tri, x + 0.5, y + 0.5, w);
            if (m > 1.0)
                gp_check_rgb("flat triangle = its last vertex (blue)", x, y, 0, 0, 255);
            else if (m < -1.0)
                gp_check_rgb("outside the triangle", x, y, 0, 0, 0);
        }
    gp_show();
}

/* ---- gouraud --------------------------------------------------------------------------- */
static void gouraud_tri(const double v[3][2], const unsigned char c[3][4])
{
    int k;
    glBegin(GL_TRIANGLES);
    for (k = 0; k < 3; k++) {
        glColor4ub(c[k][0], c[k][1], c[k][2], c[k][3]);
        glVertex3f((GLfloat)v[k][0], (GLfloat)v[k][1], 0.5f);
    }
    glEnd();
}

static void gouraud_check(const char *what, const double v[3][2], const unsigned char c[3][4])
{
    double w[3], e[4];
    int x, y, ch, k;
    for (y = 1; y < GP_BB; y += 3)
        for (x = 1; x < GP_BB; x += 3) {
            if (gpm_bary(v, x + 0.5, y + 0.5, w) < 2.0)
                continue;               /* two pixels inside: the rasteriser's edge rule is not checked here */
            for (ch = 0; ch < 4; ch++) {
                e[ch] = 0.0;
                for (k = 0; k < 3; k++)
                    e[ch] += w[k] * c[k][ch];
            }
            gp_check_rgba(what, x, y, (int)floor(e[0] + 0.5), (int)floor(e[1] + 0.5),
                          (int)floor(e[2] + 0.5), (int)floor(e[3] + 0.5));
        }
}

void gpt_gouraud(void)
{
    static const double t1[3][2] = { { 16, 16 }, { 240, 16 }, { 16, 240 } };
    static const unsigned char c1[3][4] = { { 255, 0, 0, 51 }, { 0, 255, 0, 230 }, { 0, 0, 255, 128 } };
    static const double t2[3][2] = { { 240, 240 }, { 16, 240 }, { 240, 16 } };
    static const unsigned char c2[3][4] = { { 200, 180, 40, 255 }, { 30, 90, 250, 0 },
                                            { 120, 240, 10, 100 } };
    gp_tol(3, 12);
    gp_frame(0, 0, 0, 0);
    gouraud_tri(t1, c1);
    gouraud_tri(t2, c2);
    gp_grab();
    gouraud_check("triangle red/green/blue: barycentric", t1, c1);
    gouraud_check("triangle 2 (mixed corners): barycentric", t2, c2);
    gp_show();
}

/* ---- depth ------------------------------------------------------------------------------ */
void gpt_depth(void)
{
    int x, y;
    if (!gp_need_bits("depth", gp.dbits, 1))
        return;
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glEnable(GL_DEPTH_TEST);
    glDepthMask(GL_TRUE);
    /* A: LESS - an equal depth fails, a nearer one passes */
    glDepthFunc(GL_LESS);
    glColor3f(0, 1, 0);
    gp_rect(8, 16, 80, 240, 0.5f);
    glColor3f(1, 0, 0);
    gp_rect(8, 16, 80, 240, 0.5f);
    glColor3f(0, 0, 1);
    gp_rect(8, 128, 80, 240, 0.25f);
    /* B: LEQUAL - an equal depth passes, a farther one fails */
    glDepthFunc(GL_LESS);
    glColor3f(0, 1, 0);
    gp_rect(88, 16, 160, 240, 0.5f);
    glDepthFunc(GL_LEQUAL);
    glColor3f(1, 0, 0);
    gp_rect(88, 16, 160, 240, 0.5f);
    glColor3f(0, 0, 1);
    gp_rect(88, 128, 160, 240, 0.75f);
    /* C: EQUAL - only the same depth passes */
    glDepthFunc(GL_LESS);
    glColor3f(0, 1, 0);
    gp_rect(168, 16, 240, 240, 0.5f);
    glDepthFunc(GL_EQUAL);
    glColor3f(1, 0, 0);
    gp_rect(168, 16, 240, 128, 0.5f);
    glColor3f(0, 0, 1);
    gp_rect(168, 128, 240, 240, 0.25f);
    glDisable(GL_DEPTH_TEST);
    gp_grab();
    for (y = 17; y < 239; y += 2) {
        int top = y >= 128;
        for (x = 9; x < 79; x += 2)
            gp_check_rgb(top ? "LESS: nearer blue passes" : "LESS: equal red fails (green)", x, y,
                         0, top ? 0 : 255, top ? 255 : 0);
        for (x = 89; x < 159; x += 2)
            gp_check_rgb(top ? "LEQUAL: farther blue fails (red)" : "LEQUAL: equal red passes", x, y,
                         255, 0, 0);
        for (x = 169; x < 239; x += 2)
            gp_check_rgb(top ? "EQUAL: nearer blue fails (green)" : "EQUAL: equal red passes", x, y,
                         top ? 0 : 255, top ? 255 : 0, 0);
    }
    if (gp_grab_depth())
        for (y = 18; y < 239; y += 5) {
            int top = y >= 128;
            for (x = 10; x < 79; x += 5)
                gp_check_depth("LESS column depth", x, y, top ? 0.25 : 0.5);
            for (x = 90; x < 159; x += 5)
                gp_check_depth("LEQUAL column depth", x, y, 0.5);
            for (x = 170; x < 239; x += 5)
                gp_check_depth("EQUAL column depth", x, y, 0.5);
        }
    gp_show();
}

/* ---- alpha test -------------------------------------------------------------------------- */
void gpt_alphatest(void)
{
    static const struct { GLenum f; float ref; int drawn; const char *what; } a[6] = {
        { GL_GREATER, 0.4f, 1, "GREATER 0.4, alpha 0x80: drawn" },
        { GL_GREATER, 0.6f, 0, "GREATER 0.6, alpha 0x80: not drawn" },
        { GL_LESS, 0.6f, 1, "LESS 0.6, alpha 0x80: drawn" },
        { GL_EQUAL, 128.0f / 255.0f, 1, "EQUAL 0x80/255, alpha 0x80: drawn" },
        { GL_NOTEQUAL, 128.0f / 255.0f, 0, "NOTEQUAL 0x80/255, alpha 0x80: not drawn" },
        { GL_GEQUAL, 130.0f / 255.0f, 0, "GEQUAL 0x82/255, alpha 0x80: not drawn" } };
    int i, x, y;
    double al;
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glEnable(GL_ALPHA_TEST);
    glColor4ub(0, 255, 0, 128);
    for (i = 0; i < 6; i++) {
        glAlphaFunc(a[i].f, a[i].ref);
        gp_rect((GLfloat)(8 + 40 * i), 16, (GLfloat)(40 + 40 * i), 112, 0.5f);
    }
    /* a ramp: alpha 0 at x = 16 to 1 at x = 240, GREATER 0.5 - per-pixel alpha */
    glAlphaFunc(GL_GREATER, 0.5f);
    glBegin(GL_QUADS);
    glColor4ub(0, 255, 0, 0);
    glVertex3f(16, 128, 0.5f);
    glColor4ub(0, 255, 0, 255);
    glVertex3f(240, 128, 0.5f);
    glColor4ub(0, 255, 0, 255);
    glVertex3f(240, 240, 0.5f);
    glColor4ub(0, 255, 0, 0);
    glVertex3f(16, 240, 0.5f);
    glEnd();
    glDisable(GL_ALPHA_TEST);
    gp_grab();
    for (i = 0; i < 6; i++)
        for (y = 17; y < 111; y += 2)
            for (x = 9 + 40 * i; x < 39 + 40 * i; x += 2)
                gp_check_rgb(a[i].what, x, y, 0, a[i].drawn ? 255 : 0, 0);
    for (y = 130; y < 238; y += 3)
        for (x = 17; x < 239; x++) {
            al = (x + 0.5 - 16.0) / 224.0;
            if (fabs(al - 0.5) < 3.0 / 255.0)
                continue;               /* where an 8-bit alpha and the 0.5 reference may round either way */
            gp_check_rgb(al > 0.5 ? "ramp alpha above 0.5: drawn" : "ramp alpha below 0.5: not drawn",
                         x, y, 0, al > 0.5 ? 255 : 0, 0);
        }
    gp_show();
}

/* ---- blend --------------------------------------------------------------------------------- */
static void blend_expect(int col, const char *what, int sf, int df, const double s[4],
                         const double d[4])
{
    double o[4];
    int x, y;
    gpm_blend(sf, df, s, d, o);
    for (y = 17; y < 239; y += 3)
        for (x = 9 + 60 * col; x < 59 + 60 * col; x += 3)
            gp_check_rgba(what, x, y, gpm_u8(o[0]), gpm_u8(o[1]), gpm_u8(o[2]), gpm_u8(o[3]));
}

void gpt_blend(void)
{
    static const double blue[4] = { 0, 0, 1, 1 }, red80[4] = { 1, 0, 0, 128 / 255.0 },
                        white[4] = { 1, 1, 1, 1 };
    double bg2[4] = { 100 / 255.0, 50 / 255.0, 200 / 255.0, 1 },
           s2[4] = { 200 / 255.0, 50 / 255.0, 100 / 255.0, 1 },
           bg3[4] = { 200 / 255.0, 100 / 255.0, 50 / 255.0, 1 },
           s3[4] = { 128 / 255.0, 1, 64 / 255.0, 1 }, d1[4] = { 0, 0, 0, 1 };
    int steps;
    gp_tol(3, 3);
    gp_frame(0, 0, 0, 64 / 255.0f);
    /* the backgrounds, blending off (column 1's is the clear: alpha 0x40) */
    glColor4ub(0, 0, 255, 255);
    gp_rect(8, 16, 60, 240, 0.5f);
    glColor4ub(100, 50, 200, 255);
    gp_rect(128, 16, 180, 240, 0.5f);
    glColor4ub(200, 100, 50, 255);
    gp_rect(188, 16, 240, 240, 0.5f);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glColor4ub(255, 0, 0, 128);
    gp_rect(8, 16, 60, 240, 0.5f);
    glBlendFunc(GL_DST_ALPHA, GL_ZERO);
    glColor4ub(255, 255, 255, 255);
    gp_rect(68, 16, 120, 240, 0.5f);
    glBlendFunc(GL_ONE, GL_ONE);
    glColor4ub(200, 50, 100, 255);
    gp_rect(128, 16, 180, 240, 0.5f);
    glBlendFunc(GL_DST_COLOR, GL_ZERO);
    glColor4ub(128, 255, 64, 255);
    gp_rect(188, 16, 240, 240, 0.5f);
    glDisable(GL_BLEND);
    gp_grab();
    blend_expect(0, "SRC_ALPHA/ONE_MINUS_SRC_ALPHA: red 0x80 over blue", GPM_B_SRC_ALPHA,
                 GPM_B_ONE_MINUS_SRC_ALPHA, red80, blue);
    /* DST_ALPHA reads what the framebuffer holds: the clear's 0x40 at its
     * own precision - and 1.0 with no alpha bitplanes at all (GL 1.2 4.1.7) */
    if (gp.abits > 0) {
        steps = gp.abits >= 8 ? 255 : (1 << gp.abits) - 1;
        d1[3] = floor(64.0 / 255.0 * steps + 0.5) / steps;
    }
    if (gp.abits > 0 && gp.abits < 8)
        gp_tol(3 + gpm_quantum(gp.abits), 3 + gpm_quantum(gp.abits));
    blend_expect(1, gp.abits ? "DST_ALPHA/ZERO: white x the clear's alpha 0x40"
                             : "DST_ALPHA/ZERO: no alpha bitplanes - destination alpha is 1.0",
                 GPM_B_DST_ALPHA, GPM_B_ZERO, white, d1);
    gp_tol(3, 3);
    blend_expect(2, "ONE/ONE: 64,32,c8 + c8,32,64, clamped", GPM_B_ONE, GPM_B_ONE, s2, bg2);
    blend_expect(3, "DST_COLOR/ZERO: modulate the background", GPM_B_DST_COLOR, GPM_B_ZERO, s3, bg3);
    gp_show();
}

/* ---- the texture environments ---------------------------------------------------------- */
static const unsigned char FRAG[4] = { 0x99, 0xcc, 0x66, 0xcc };   /* the vertex colour */
static const unsigned char ENVC[4] = { 0x33, 0x66, 0xff, 0x99 };   /* TEXTURE_ENV_COLOR */

/* the 4x4 texture at quadrant q's 128x128 cell, every texel's pixels against
 * the environment's formula */
static void env_check(int q, const char *what, int genv, int has_alpha, const unsigned char *t)
{
    double f[4], c[4], tx[4], o[4];
    int i, j, x, y, x0 = (q & 1) * 128, y0 = (q >> 1) * 128;
    to_f(FRAG, f, 4);
    to_f(ENVC, c, 4);
    for (j = 0; j < 4; j++)
        for (i = 0; i < 4; i++) {
            to_f(t + (j * 4 + i) * 4, tx, 4);
            gpm_texenv(genv, has_alpha, f, tx, c, o);
            TEXEL_PIXELS(x0, y0, 128, 128, 4, i, j, 3, x, y)
                gp_check_rgba(what, x, y, gpm_u8(o[0]), gpm_u8(o[1]), gpm_u8(o[2]), gpm_u8(o[3]));
        }
}

static void env_quads(const GLenum *env, int n)
{
    int q;
    for (q = 0; q < n; q++) {
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLint)env[q]);
        gp_rect_uv((GLfloat)((q & 1) * 128), (GLfloat)((q >> 1) * 128), (GLfloat)((q & 1) * 128 + 128),
                   (GLfloat)((q >> 1) * 128 + 128), 0.5f, 0, 0, 1, 1);
    }
}

void gpt_texenv(void)
{
    static const GLenum env[4] = { GL_REPLACE, GL_MODULATE, GL_DECAL, GL_BLEND };
    static const int genv[4] = { GPM_ENV_REPLACE, GPM_ENV_MODULATE, GPM_ENV_DECAL, GPM_ENV_BLEND };
    static const char *const name[2][4] = {
        { "RGBA texture REPLACE", "RGBA texture MODULATE", "RGBA texture DECAL", "RGBA texture BLEND" },
        { "RGB texture REPLACE", "RGB texture MODULATE", "RGB texture DECAL", "RGB texture BLEND" } };
    unsigned char t[64], rgb[48], t1[64];
    GLfloat ec[4];
    int pass, k, q, tq;
    tex44(t);
    for (k = 0; k < 16; k++) {
        memcpy(rgb + 3 * k, t + 4 * k, 3);
        memcpy(t1 + 4 * k, t + 4 * k, 3);
        t1[4 * k + 3] = 255;            /* the RGB texture as the formula sees it */
    }
    for (k = 0; k < 4; k++)
        ec[k] = ENVC[k] / 255.0f;
    for (pass = 0; pass < 2 && gp_running(); pass++) {
        gp_frame(0, 0, 0, 0);
        if (pass == 0)
            gp_tex2d(4, 4, t, GL_NEAREST, GL_NEAREST, GL_REPEAT);
        else
            gp_tex2d_rgb(4, 4, rgb, GL_NEAREST, GL_NEAREST, GL_REPEAT);
        tq = gp_tex_quant(GL_TEXTURE_2D);
        gp_tol(3 + tq, 3 + tq);
        glEnable(GL_TEXTURE_2D);
        glTexEnvfv(GL_TEXTURE_ENV, GL_TEXTURE_ENV_COLOR, ec);
        glColor4ub(FRAG[0], FRAG[1], FRAG[2], FRAG[3]);
        env_quads(env, 4);
        glDisable(GL_TEXTURE_2D);
        gp_grab();
        for (q = 0; q < 4; q++)
            env_check(q, name[pass][q], genv[q], pass == 0, pass == 0 ? t : t1);
        gp_show();
    }
}

void gpt_texenv_add(void)
{
    static const GLenum env[2] = { GL_ADD, GL_ADD };
    unsigned char t[64], rgb[48], t1[64];
    int k, tq;
    if (!gp_has("GL_EXT_texture_env_add") && !gp_need_core(1, 3, "GL_ARB_texture_env_add"))
        return;
    tex44(t);
    for (k = 0; k < 16; k++) {
        memcpy(rgb + 3 * k, t + 4 * k, 3);
        memcpy(t1 + 4 * k, t + 4 * k, 3);
        t1[4 * k + 3] = 255;
    }
    gp_frame(0, 0, 0, 0);
    glColor4ub(FRAG[0], FRAG[1], FRAG[2], FRAG[3]);
    glEnable(GL_TEXTURE_2D);
    gp_tex2d(4, 4, t, GL_NEAREST, GL_NEAREST, GL_REPEAT);
    tq = gp_tex_quant(GL_TEXTURE_2D);
    env_quads(env, 1);                  /* quadrant 0: RGBA */
    gp_tex2d_rgb(4, 4, rgb, GL_NEAREST, GL_NEAREST, GL_REPEAT);
    tq = tq > gp_tex_quant(GL_TEXTURE_2D) ? tq : gp_tex_quant(GL_TEXTURE_2D);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_ADD);
    gp_rect_uv(128, 0, 256, 128, 0.5f, 0, 0, 1, 1);    /* quadrant 1: RGB */
    glDisable(GL_TEXTURE_2D);
    gp_tol(3 + tq, 3 + tq);
    gp_grab();
    env_check(0, "RGBA texture ADD (colour clamped, alpha modulated)", GPM_ENV_ADD, 1, t);
    env_check(1, "RGB texture ADD (alpha = the fragment's)", GPM_ENV_ADD, 0, t1);
    gp_show();
}

/* ---- ARB_multitexture ------------------------------------------------------------------- */
void gpt_multitex(void)
{
    static const unsigned char b[4 * 3] = { 0xff, 0x99, 0x66, 0x66, 0xff, 0xcc,
                                            0xcc, 0x66, 0xff, 0x99, 0xcc, 0x33 };
    unsigned char t[64];
    double f[4], ta[4], tb[3], u1, v1;
    int pass, x, y, ia, ja, ib, jb, ch, tq;
    if (!gp_need_units(2))
        return;
    tex44(t);
    to_f(FRAG, f, 4);
    for (pass = 0; pass < 2 && gp_running(); pass++) {
        gp_frame(0, 0, 0, 0);
        glColor4ub(FRAG[0], FRAG[1], FRAG[2], FRAG[3]);
        glActiveTextureARB(GL_TEXTURE0_ARB);
        glEnable(GL_TEXTURE_2D);
        gp_tex2d(4, 4, t, GL_NEAREST, GL_NEAREST, GL_REPEAT);
        tq = gp_tex_quant(GL_TEXTURE_2D);
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, pass ? GL_REPLACE : GL_MODULATE);
        glActiveTextureARB(GL_TEXTURE1_ARB);
        glEnable(GL_TEXTURE_2D);
        gp_tex2d_rgb(2, 2, b, GL_NEAREST, GL_NEAREST, GL_REPEAT);
        if (gp_tex_quant(GL_TEXTURE_2D) > tq)
            tq = gp_tex_quant(GL_TEXTURE_2D);
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
        /* unit 0: 0..1 over the scene (64-px texels); unit 1: 0.1..1.1 (128-px
         * texels whose edges fall at x = 102.4 and 230.4, not on unit 0's) */
        glBegin(GL_QUADS);
        glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 0, 0);
        glMultiTexCoord2fARB(GL_TEXTURE1_ARB, 0.1f, 0.1f);
        glVertex3f(0, 0, 0.5f);
        glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 1, 0);
        glMultiTexCoord2fARB(GL_TEXTURE1_ARB, 1.1f, 0.1f);
        glVertex3f(256, 0, 0.5f);
        glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 1, 1);
        glMultiTexCoord2fARB(GL_TEXTURE1_ARB, 1.1f, 1.1f);
        glVertex3f(256, 256, 0.5f);
        glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 0, 1);
        glMultiTexCoord2fARB(GL_TEXTURE1_ARB, 0.1f, 1.1f);
        glVertex3f(0, 256, 0.5f);
        glEnd();
        glDisable(GL_TEXTURE_2D);
        glActiveTextureARB(GL_TEXTURE0_ARB);
        glDisable(GL_TEXTURE_2D);
        gp_tol(3 + tq, 3 + tq);
        gp_grab();
        for (y = 1; y < GP_BB; y += 4)
            for (x = 1; x < GP_BB; x += 4) {
                double fu, fv, o[4];
                if (x % 64 == 0 || x % 64 == 63 || y % 64 == 0 || y % 64 == 63)
                    continue;           /* unit 0's texel edges */
                u1 = 0.1 + (x + 0.5) / 256.0;
                v1 = 0.1 + (y + 0.5) / 256.0;
                fu = u1 * 2.0 - floor(u1 * 2.0 + 0.5);
                fv = v1 * 2.0 - floor(v1 * 2.0 + 0.5);
                if (fabs(fu) * 128.0 < 1.5 || fabs(fv) * 128.0 < 1.5)
                    continue;           /* unit 1's */
                ia = x / 64;
                ja = y / 64;
                ib = (int)floor((u1 - floor(u1)) * 2.0);
                jb = (int)floor((v1 - floor(v1)) * 2.0);
                to_f(t + (ja * 4 + ia) * 4, ta, 4);
                to_f(b + (jb * 2 + ib) * 3, tb, 3);
                for (ch = 0; ch < 3; ch++)
                    o[ch] = (pass ? ta[ch] : f[ch] * ta[ch]) * tb[ch];
                o[3] = pass ? ta[3] : f[3] * ta[3];
                gp_check_rgba(pass ? "unit 0 REPLACE, unit 1 MODULATE" :
                              "unit 0 MODULATE x colour, unit 1 MODULATE", x, y, gpm_u8(o[0]),
                              gpm_u8(o[1]), gpm_u8(o[2]), gpm_u8(o[3]));
            }
        gp_show();
    }
}

/* ---- texture_env_combine ------------------------------------------------------------------ */
static const unsigned char PRIM[4] = { 0x66, 0xcc, 0x33, 0x99 };    /* the primary colour */
static const unsigned char KONST[4] = { 0x99, 0x33, 0xcc, 0x66 };   /* TEXTURE_ENV_COLOR */

typedef struct {
    int fn;
    GLenum mode;
    int op1;
    GLenum op1gl;
    float scale;
    int swap;                   /* sources 0 and 1 swapped: primary first (SUBTRACT the other way) */
    const char *what;
} combine_cfg;

static void combine_setup(const combine_cfg *c)
{
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB_ARB, (GLint)c->mode);
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_ALPHA_ARB, (GLint)c->mode);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_RGB_ARB, c->swap ? GL_PRIMARY_COLOR_ARB : GL_TEXTURE);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE1_RGB_ARB, c->swap ? GL_TEXTURE : GL_PRIMARY_COLOR_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE2_RGB_ARB, GL_CONSTANT_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_RGB_ARB, GL_SRC_COLOR);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND1_RGB_ARB, (GLint)c->op1gl);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND2_RGB_ARB, GL_SRC_ALPHA);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_ALPHA_ARB, c->swap ? GL_PRIMARY_COLOR_ARB : GL_TEXTURE);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE1_ALPHA_ARB, c->swap ? GL_TEXTURE : GL_PRIMARY_COLOR_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE2_ALPHA_ARB, GL_CONSTANT_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_ALPHA_ARB, GL_SRC_ALPHA);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND1_ALPHA_ARB, GL_SRC_ALPHA);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND2_ALPHA_ARB, GL_SRC_ALPHA);
    glTexEnvf(GL_TEXTURE_ENV, GL_RGB_SCALE_ARB, c->scale);
    glTexEnvf(GL_TEXTURE_ENV, GL_ALPHA_SCALE, 1.0f);
}

/* cells 64 wide and 128 tall, four to a row: the 4x4 texture 16x32 px a texel */
static void combine_run(const combine_cfg *cfg, int n)
{
    unsigned char t[64];
    double p[4], k[4], tx[4], o[4], a0, a1, a2;
    GLfloat kc[4];
    int c, i, j, x, y, ch, x0, y0, tq;
    tex44(t);
    to_f(PRIM, p, 4);
    to_f(KONST, k, 4);
    for (ch = 0; ch < 4; ch++)
        kc[ch] = KONST[ch] / 255.0f;
    gp_frame(0, 0, 0, 0);
    glColor4ub(PRIM[0], PRIM[1], PRIM[2], PRIM[3]);
    glEnable(GL_TEXTURE_2D);
    gp_tex2d(4, 4, t, GL_NEAREST, GL_NEAREST, GL_REPEAT);
    tq = gp_tex_quant(GL_TEXTURE_2D);
    glTexEnvfv(GL_TEXTURE_ENV, GL_TEXTURE_ENV_COLOR, kc);
    for (c = 0; c < n; c++) {
        combine_setup(&cfg[c]);
        x0 = (c % 4) * 64;
        y0 = (c / 4) * 128;
        gp_rect_uv((GLfloat)x0, (GLfloat)y0, (GLfloat)(x0 + 64), (GLfloat)(y0 + 128), 0.5f, 0, 0, 1, 1);
    }
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    glDisable(GL_TEXTURE_2D);
    gp_tol(3 + tq, 12 + tq);
    gp_grab();
    for (c = 0; c < n; c++) {
        x0 = (c % 4) * 64;
        y0 = (c / 4) * 128;
        for (j = 0; j < 4; j++)
            for (i = 0; i < 4; i++) {
                const double *s0, *s1;
                to_f(t + (j * 4 + i) * 4, tx, 4);
                s0 = cfg[c].swap ? p : tx;
                s1 = cfg[c].swap ? tx : p;
                for (ch = 0; ch < 3; ch++) {
                    a0 = gpm_operand(GPM_OP_COLOR, s0[ch], s0[3]);
                    a1 = gpm_operand(cfg[c].op1, s1[ch], s1[3]);
                    a2 = gpm_operand(GPM_OP_ALPHA, k[ch], k[3]);
                    o[ch] = gpm_combine(cfg[c].fn, a0, a1, a2, cfg[c].scale);
                }
                o[3] = gpm_combine(cfg[c].fn, s0[3], s1[3], k[3], 1.0);
                TEXEL_PIXELS(x0, y0, 64, 128, 4, i, j, 3, x, y)
                    gp_check_rgba(cfg[c].what, x, y, gpm_u8(o[0]), gpm_u8(o[1]), gpm_u8(o[2]),
                                  gpm_u8(o[3]));
            }
    }
    gp_show();
}

void gpt_combine(void)
{
    static const combine_cfg cfg[8] = {
        { GPM_C_REPLACE, GL_REPLACE, GPM_OP_COLOR, GL_SRC_COLOR, 1.0f, 0, "COMBINE REPLACE" },
        { GPM_C_MODULATE, GL_MODULATE, GPM_OP_COLOR, GL_SRC_COLOR, 1.0f, 0, "COMBINE MODULATE" },
        { GPM_C_ADD, GL_ADD, GPM_OP_COLOR, GL_SRC_COLOR, 1.0f, 0, "COMBINE ADD" },
        { GPM_C_ADD_SIGNED, GL_ADD_SIGNED_ARB, GPM_OP_COLOR, GL_SRC_COLOR, 1.0f, 0,
          "COMBINE ADD_SIGNED" },
        { GPM_C_INTERPOLATE, GL_INTERPOLATE_ARB, GPM_OP_COLOR, GL_SRC_COLOR, 1.0f, 0,
          "COMBINE INTERPOLATE by the constant's alpha" },
        { GPM_C_MODULATE, GL_MODULATE, GPM_OP_ONE_MINUS_COLOR, GL_ONE_MINUS_SRC_COLOR, 1.0f, 0,
          "COMBINE MODULATE, operand 1 ONE_MINUS_SRC_COLOR (DOOM 3's inverse modulate)" },
        { GPM_C_MODULATE, GL_MODULATE, GPM_OP_COLOR, GL_SRC_COLOR, 2.0f, 0,
          "COMBINE MODULATE x RGB_SCALE 2" },
        { GPM_C_ADD_SIGNED, GL_ADD_SIGNED_ARB, GPM_OP_COLOR, GL_SRC_COLOR, 2.0f, 0,
          "COMBINE ADD_SIGNED x RGB_SCALE 2" } };
    if (!gp_has("GL_EXT_texture_env_combine") &&
        !gp_need_core(1, 3, "GL_ARB_texture_env_combine"))
        return;
    combine_run(cfg, 8);
}

void gpt_combine_subtract(void)
{
    static const combine_cfg cfg[3] = {
        { GPM_C_SUBTRACT, GL_SUBTRACT_ARB, GPM_OP_COLOR, GL_SRC_COLOR, 1.0f, 0,
          "COMBINE SUBTRACT texture - primary" },
        { GPM_C_SUBTRACT, GL_SUBTRACT_ARB, GPM_OP_COLOR, GL_SRC_COLOR, 1.0f, 1,
          "COMBINE SUBTRACT primary - texture" },
        { GPM_C_SUBTRACT, GL_SUBTRACT_ARB, GPM_OP_COLOR, GL_SRC_COLOR, 2.0f, 0,
          "COMBINE SUBTRACT x RGB_SCALE 2" } };
    /* SUBTRACT is ARB_texture_env_combine's (and GL 1.3's), not the EXT's */
    if (!gp_need_core(1, 3, "GL_ARB_texture_env_combine"))
        return;
    combine_run(cfg, 3);
}

/* ---- polygon offset ------------------------------------------------------------------------ */
static void slope_quad(float x0, float x1, float y0, float y1)
{
    glBegin(GL_QUADS);
    glVertex3f(x0, y0, 0.3f);
    glVertex3f(x1, y0, 0.7f);
    glVertex3f(x1, y1, 0.7f);
    glVertex3f(x0, y1, 0.3f);
    glEnd();
}

void gpt_polyoffset(void)
{
    static const struct { float factor, units; int slope, red; const char *what; } c[5] = {
        { 0, 0, 0, 0, "coplanar, no offset: LESS keeps the first (green)" },
        { 0, -4, 0, 1, "units -4: pulled in front (red)" },
        { 0, 4, 0, 0, "units +4: pushed behind (green)" },
        { -2, 0, 1, 1, "sloped, factor -2: pulled in front (red)" },
        { 2, 0, 1, 0, "sloped, factor +2: pushed behind (green)" } };
    int i, x, y;
    float x0, x1;
    if (!gp_need_bits("depth", gp.dbits, 1))
        return;
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LESS);
    for (i = 0; i < 5; i++) {
        x0 = (GLfloat)(8 + 48 * i);
        x1 = x0 + 40.0f;
        glDisable(GL_POLYGON_OFFSET_FILL);
        glColor3f(0, 1, 0);
        if (c[i].slope)
            slope_quad(x0, x1, 16, 240);
        else
            gp_rect(x0, 16, x1, 240, 0.5f);
        if (c[i].factor != 0 || c[i].units != 0) {
            glEnable(GL_POLYGON_OFFSET_FILL);
            glPolygonOffset(c[i].factor, c[i].units);
        }
        glColor3f(1, 0, 0);
        if (c[i].slope)
            slope_quad(x0, x1, 16, 240);
        else
            gp_rect(x0, 16, x1, 240, 0.5f);
    }
    glDisable(GL_POLYGON_OFFSET_FILL);
    glDisable(GL_DEPTH_TEST);
    gp_grab();
    for (i = 0; i < 5; i++)
        for (y = 17; y < 239; y += 2)
            for (x = 9 + 48 * i; x < 47 + 48 * i; x += 2)
                gp_check_rgb(c[i].what, x, y, c[i].red ? 255 : 0, c[i].red ? 0 : 255, 0);
    gp_show();
}

/* ---- scissor -------------------------------------------------------------------------------- */
void gpt_scissor(void)
{
    int x, y, in;
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glEnable(GL_SCISSOR_TEST);
    glScissor(gp.vx + 40, gp.vy + 60, 100, 50);     /* window coordinates */
    glColor3f(1, 1, 1);
    gp_rect(0, 0, 256, 256, 0.5f);
    glDisable(GL_SCISSOR_TEST);
    gp_grab();
    for (y = 0; y < GP_BB; y++)
        for (x = 0; x < GP_BB; x++) {
            in = x >= 40 && x < 140 && y >= 60 && y < 110;
            gp_check_rgb(in ? "inside the scissor" : "outside the scissor", x, y, in ? 255 : 0,
                         in ? 255 : 0, in ? 255 : 0);
        }
    gp_show();
}

/* ---- write masks ------------------------------------------------------------------------------ */
void gpt_masks(void)
{
    char parts[160] = "";
    int x, y, left, smask;
    gp_tol(0, 0);
    /* colour mask: red and blue written, green and alpha kept */
    gp_frame(0x20 / 255.0f, 0x40 / 255.0f, 0x60 / 255.0f, 0x80 / 255.0f);
    glColorMask(GL_TRUE, GL_FALSE, GL_TRUE, GL_FALSE);
    glColor4f(1, 1, 1, 1);
    gp_rect(0, 0, 128, 256, 0.5f);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    gp_grab();
    for (y = 0; y < GP_BB; y += 2)
        for (x = 0; x < GP_BB; x += 2) {
            left = x < 128;
            gp_check_rgba(left ? "colour mask R_B_: white keeps green 40 and alpha 80"
                               : "colour mask: outside the quad", x, y, left ? 255 : 0x20, 0x40,
                          left ? 255 : 0x60, 0x80);
        }
    gp_show();
    /* depth mask: a near quad drawn with depth writes off leaves the far one to pass */
    if (gp.dbits > 0 && gp_running()) {
        gp_frame(0, 0, 0, 0);
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LESS);
        glDepthMask(GL_FALSE);
        glColor3f(0, 0, 1);
        gp_rect(16, 16, 240, 240, 0.25f);
        glDepthMask(GL_TRUE);
        glColor3f(1, 0, 0);
        gp_rect(16, 16, 240, 240, 0.75f);
        glDisable(GL_DEPTH_TEST);
        gp_grab();
        for (y = 17; y < 239; y += 3)
            for (x = 17; x < 239; x += 3)
                gp_check_rgb("depth mask off: the near quad wrote no depth, the far one passes",
                             x, y, 255, 0, 0);
        if (gp_grab_depth())
            for (y = 18; y < 239; y += 9)
                for (x = 18; x < 239; x += 9)
                    gp_check_depth("depth = the far quad's 0.75", x, y, 0.75);
        gp_show();
    } else {
        strcat(parts, "depth mask: no depth buffer; ");
    }
    /* stencil write mask, through a REPLACE and through a clear */
    if (gp.sbits >= 4 && gp_running()) {
        smask = gp.sbits >= 8 ? 255 : (1 << gp.sbits) - 1;
        gp_frame(0, 0, 0, 0);
        glEnable(GL_STENCIL_TEST);
        glStencilFunc(GL_ALWAYS, 0xff, ~0u);
        glStencilOp(GL_KEEP, GL_KEEP, GL_REPLACE);
        glStencilMask(0x03);
        glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
        gp_rect(0, 0, 128, 256, 0.5f);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        glStencilMask(0x0c);
        glClearStencil(0xff);
        glClear(GL_STENCIL_BUFFER_BIT);
        glStencilMask(~0u);
        glDisable(GL_STENCIL_TEST);
        if (gp_grab_stencil())
            for (y = 1; y < GP_BB; y += 3)
                for (x = 1; x < GP_BB; x += 3) {
                    left = x < 128;
                    gp_check_stencil(left ? "stencil mask 03 REPLACE ff, then a clear under mask 0c"
                                          : "a clear under stencil mask 0c", x, y,
                                     (left ? 0x0f : 0x0c) & smask);
                }
        gp_show();
    } else {
        strcat(parts, "stencil mask: fewer than 4 stencil bits");
    }
    if (parts[0])
        gp_extra(",\"parts_skipped\":\"%s\"", parts);
}

/* ---- destination alpha ---------------------------------------------------------------------- */
static int alpha_stored(int a8)
{
    int steps = gp.abits >= 8 ? 255 : (1 << gp.abits) - 1;
    return (int)floor(floor(a8 / 255.0 * steps + 0.5) / steps * 255.0 + 0.5);
}

void gpt_dstalpha(void)
{
    static const int a[4] = { 0x40, 0x80, 0xc0, 0xff };
    int i, x, y, s, q;
    if (!gp_need_bits("destination alpha", gp.abits, 1))
        return;
    q = gp.abits < 8 ? gpm_quantum(gp.abits) : 0;
    gp_tol(2 + q, 2 + q);
    gp_frame(0, 0, 0, 0);
    /* 1: alpha alone written - DOOM 3's falloff pass */
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);
    for (i = 0; i < 4; i++) {
        glColor4ub(255, 255, 255, (GLubyte)a[i]);
        gp_rect((GLfloat)(8 + 60 * i), 16, (GLfloat)(60 + 60 * i), 240, 0.5f);
    }
    gp_grab();
    for (i = 0; i < 4; i++)
        for (y = 17; y < 239; y += 3)
            for (x = 9 + 60 * i; x < 59 + 60 * i; x += 3)
                gp_check_rgba("alpha-only write: colour kept black, alpha stored", x, y, 0, 0, 0,
                              alpha_stored(a[i]));
    /* 2: colour weighted by the stored alpha, alpha kept - the diffuse pass */
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_FALSE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_DST_ALPHA, GL_ONE);
    glColor4ub(255, 255, 255, 255);
    gp_rect(8, 16, 240, 240, 0.5f);
    gp_grab();
    for (i = 0; i < 4; i++)
        for (y = 17; y < 239; y += 3)
            for (x = 9 + 60 * i; x < 59 + 60 * i; x += 3) {
                s = alpha_stored(a[i]);
                gp_check_rgba("DST_ALPHA/ONE: white x the stored alpha, alpha masked", x, y, s, s,
                              s, s);
            }
    /* 3: alpha x alpha, colour kept - the DOT3 pass's DST_ALPHA/ZERO */
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);
    glBlendFunc(GL_DST_ALPHA, GL_ZERO);
    glColor4ub(0, 0, 0, 0x80);
    gp_rect(8, 16, 240, 240, 0.5f);
    glDisable(GL_BLEND);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    gp_grab();
    for (i = 0; i < 4; i++)
        for (y = 17; y < 239; y += 3)
            for (x = 9 + 60 * i; x < 59 + 60 * i; x += 3) {
                s = alpha_stored(a[i]);
                gp_check_rgba("DST_ALPHA/ZERO on alpha: 0x80 x the stored alpha", x, y, s, s, s,
                              alpha_stored(gpm_u8(s / 255.0 * 128.0 / 255.0)));
            }
    gp_show();
}

/* ---- stencil ------------------------------------------------------------------------------------ */
/* column c (36 px wide); part 0 = rows 8..123, 1 = rows 132..247, 2 = both and the gap */
static void st_rect(int c, int part)
{
    float x0 = (GLfloat)(4 + 42 * c), y0 = part == 1 ? 132.0f : 8.0f,
          y1 = part == 0 ? 124.0f : 248.0f;
    gp_rect(x0, y0, x0 + 36.0f, y1, 0.5f);
}

static void st_op(GLenum op, int ref)
{
    glStencilFunc(GL_ALWAYS, ref, ~0u);
    glStencilOp(GL_KEEP, GL_KEEP, op);
}

/* every pixel of column c's part, one pixel in, against fn's expectation */
#define ST_PIXELS(c, part, sx, sy)                                                   \
    for (sy = ((part) ? 133 : 9); sy < ((part) ? 247 : 123); sy += 3)               \
        for (sx = 5 + 42 * (c); sx < 39 + 42 * (c); sx += 3)

void gpt_stencil(void)
{
    static const char *const cname[6] = { "INCR x3 (+1 on top)", "REPLACE 2 then DECR x3 / x1",
                                          "REPLACE max then INCR (clamped)", "REPLACE 5 then KEEP",
                                          "REPLACE 0a then INVERT", "REPLACE 7 then ZERO on top" };
    int s[6][2], col[6][2][3], smax, c, p, x, y, k;
    if (!gp_need_bits("stencil", gp.sbits, 4))
        return;
    smax = gp.sbits >= 8 ? 255 : (1 << gp.sbits) - 1;
    s[0][0] = 3; s[0][1] = 4;
    s[1][0] = 0; s[1][1] = 1;
    s[2][0] = s[2][1] = smax;
    s[3][0] = s[3][1] = 5;
    s[4][0] = s[4][1] = ~0x0a & smax;
    s[5][0] = 7; s[5][1] = 0;
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glEnable(GL_STENCIL_TEST);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
    st_op(GL_INCR, 0);
    for (k = 0; k < 3; k++)
        st_rect(0, 2);
    st_rect(0, 1);
    st_op(GL_REPLACE, 2);
    st_rect(1, 2);
    st_op(GL_DECR, 0);
    for (k = 0; k < 3; k++)
        st_rect(1, 0);
    st_rect(1, 1);
    st_op(GL_REPLACE, smax);
    st_rect(2, 2);
    st_op(GL_INCR, 0);
    st_rect(2, 2);
    st_op(GL_REPLACE, 5);
    st_rect(3, 2);
    st_op(GL_KEEP, 0);
    st_rect(3, 2);
    st_rect(3, 2);
    st_op(GL_REPLACE, 0x0a);
    st_rect(4, 2);
    st_op(GL_INVERT, 0);
    st_rect(4, 2);
    st_op(GL_REPLACE, 7);
    st_rect(5, 2);
    st_op(GL_ZERO, 0);
    st_rect(5, 1);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    if (gp_grab_stencil())
        for (c = 0; c < 6; c++)
            for (p = 0; p < 2; p++)
                ST_PIXELS(c, p, x, y)
                    gp_check_stencil(cname[c], x, y, s[c][p]);
    /* stencil-tested draws over what is now in the buffer */
    memset(col, 0, sizeof col);
    glStencilOp(GL_KEEP, GL_KEEP, GL_KEEP);
    glStencilFunc(GL_EQUAL, 3, ~0u);
    glColor3f(0, 1, 0);
    gp_rect(0, 0, 256, 256, 0.5f);
    for (c = 0; c < 6; c++)
        for (p = 0; p < 2; p++)
            if (s[c][p] == 3)
                col[c][p][1] = 255;
    gp_grab();
    for (c = 0; c < 6; c++)
        for (p = 0; p < 2; p++)
            ST_PIXELS(c, p, x, y)
                gp_check_rgb("EQUAL 3: green only where the stencil is 3", x, y, col[c][p][0],
                             col[c][p][1], col[c][p][2]);
    glStencilFunc(GL_NOTEQUAL, 0, ~0u);
    glColor3f(1, 0, 0);
    gp_rect(0, 132, 256, 248, 0.5f);
    glStencilFunc(GL_EQUAL, 1, 1u);
    glColor3f(0, 0, 1);
    gp_rect(0, 8, 256, 124, 0.5f);
    glDisable(GL_STENCIL_TEST);
    for (c = 0; c < 6; c++) {
        if (s[c][1] != 0) {
            col[c][1][0] = 255;
            col[c][1][1] = col[c][1][2] = 0;
        }
        if (s[c][0] & 1) {
            col[c][0][0] = col[c][0][1] = 0;
            col[c][0][2] = 255;
        }
    }
    gp_grab();
    for (c = 0; c < 6; c++)
        for (p = 0; p < 2; p++)
            ST_PIXELS(c, p, x, y)
                gp_check_rgb(p ? "NOTEQUAL 0 (top): red where the stencil is not 0"
                               : "EQUAL 1 under mask 1 (bottom): blue where the stencil is odd",
                             x, y, col[c][p][0], col[c][p][1], col[c][p][2]);
    gp_show();
}

void gpt_stencil_wrap(void)
{
    static const char *const cname[4] = { "REPLACE max then INCR_WRAP -> 0",
                                          "REPLACE 0 then DECR_WRAP -> max",
                                          "REPLACE max-1 then INCR_WRAP x2",
                                          "REPLACE 1 then DECR_WRAP x3" };
    int want[4], smax, c, x, y;
    if (!gp_need_bits("stencil", gp.sbits, 1) || !gp_need_core(1, 4, "GL_EXT_stencil_wrap"))
        return;
    smax = gp.sbits >= 8 ? 255 : (1 << gp.sbits) - 1;
    want[0] = 0;
    want[1] = smax;
    want[2] = (smax - 1 + 2) & smax;
    want[3] = (1 - 3) & smax;
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glEnable(GL_STENCIL_TEST);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
    st_op(GL_REPLACE, smax);
    st_rect(0, 2);
    st_op(GL_INCR_WRAP_EXT, 0);
    st_rect(0, 2);
    st_op(GL_REPLACE, 0);
    st_rect(1, 2);
    st_op(GL_DECR_WRAP_EXT, 0);
    st_rect(1, 2);
    st_op(GL_REPLACE, smax - 1);
    st_rect(2, 2);
    st_op(GL_INCR_WRAP_EXT, 0);
    st_rect(2, 2);
    st_rect(2, 2);
    st_op(GL_REPLACE, 1);
    st_rect(3, 2);
    st_op(GL_DECR_WRAP_EXT, 0);
    st_rect(3, 2);
    st_rect(3, 2);
    st_rect(3, 2);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glDisable(GL_STENCIL_TEST);
    if (gp_grab_stencil())
        for (c = 0; c < 4; c++) {
            ST_PIXELS(c, 0, x, y)
                gp_check_stencil(cname[c], x, y, want[c]);
            ST_PIXELS(c, 1, x, y)
                gp_check_stencil(cname[c], x, y, want[c]);
        }
    gp_show();
}

/* ---- mipmaps and LOD bias ---------------------------------------------------------------------- */
static const unsigned char LVL[7][4] = { { 255, 0, 0, 255 }, { 0, 255, 0, 255 }, { 0, 0, 255, 255 },
                                         { 255, 255, 0, 255 }, { 255, 0, 255, 255 },
                                         { 0, 255, 255, 255 }, { 255, 255, 255, 255 } };

/* a 64x64 texture, all 7 levels, each one solid: level 0 red, 1 green, 2 blue,
 * 3 yellow, 4 magenta, 5 cyan, 6 white */
static void mip_tex(GLenum minf, GLenum magf)
{
    static unsigned char px[64 * 64 * 4];
    GLuint t = 0;
    int l, s, k;
    glGenTextures(1, &t);
    gp_track_tex(t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLint)minf);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLint)magf);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
    for (l = 0, s = 64; s >= 1; l++, s >>= 1) {
        for (k = 0; k < s * s; k++)
            memcpy(px + k * 4, LVL[l], 4);
        glTexImage2D(GL_TEXTURE_2D, l, GL_RGBA8, s, s, 0, GL_RGBA, GL_UNSIGNED_BYTE, px);
    }
}

/* the solid quad's pixels, one in from its edges, against a level's colour */
static void level_check(const char *what, int x0, int y0, int size, int lvl)
{
    int x, y;
    for (y = y0 + 1; y < y0 + size - 1; y += (size > 16 ? 3 : 1))
        for (x = x0 + 1; x < x0 + size - 1; x += (size > 16 ? 3 : 1))
            gp_check_rgb(what, x, y, LVL[lvl][0], LVL[lvl][1], LVL[lvl][2]);
}

void gpt_mipmap(void)
{
    /* NEAREST_MIPMAP_NEAREST: level d = ceil(lambda + 1/2) - 1 for lambda > 1/2
     * (GL 1.2 section 3.8.8), lambda = log2(64 texels / size px): 128 and 64 px
     * magnify (level 0), 32 px lambda 1, 16 px 2, 8 px 3, 4 px 4 */
    static const struct { int x, y, size, lvl; const char *what; } q[6] = {
        { 0, 128, 128, 0, "128 px (0.5 texel a pixel): level 0" },
        { 136, 136, 64, 0, "64 px (1:1): level 0" },
        { 208, 136, 32, 1, "32 px (2:1): level 1" },
        { 8, 8, 16, 2, "16 px (4:1): level 2" },
        { 40, 8, 8, 3, "8 px (8:1): level 3" },
        { 64, 8, 4, 4, "4 px (16:1): level 4" } };
    int pass, i;
    for (pass = 0; pass < 2 && gp_running(); pass++) {
        gp_tol(0, 0);
        gp_frame(0, 0, 0, 0);
        glEnable(GL_TEXTURE_2D);
        /* pass 1: LINEAR_MIPMAP_NEAREST + LINEAR - solid levels read alike */
        mip_tex(pass ? GL_LINEAR_MIPMAP_NEAREST : GL_NEAREST_MIPMAP_NEAREST,
                pass ? GL_LINEAR : GL_NEAREST);
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
        for (i = 0; i < 6; i++)
            gp_rect_uv((GLfloat)q[i].x, (GLfloat)q[i].y, (GLfloat)(q[i].x + q[i].size),
                       (GLfloat)(q[i].y + q[i].size), 0.5f, 0, 0, 1, 1);
        glDisable(GL_TEXTURE_2D);
        gp_grab();
        for (i = 0; i < 6; i++)
            level_check(q[i].what, q[i].x, q[i].y, q[i].size, q[i].lvl);
        gp_show();
    }
}

void gpt_lodbias(void)
{
    static const struct { float bias; int lvl; const char *what; } b[4] = {
        { 0.0f, 1, "32 px (2:1), bias 0: level 1" },
        { -1.0f, 0, "bias -1: level 0" },
        { 1.0f, 2, "bias +1: level 2" },
        { 2.0f, 3, "bias +2: level 3" } };
    GLfloat maxbias = 0.0f;
    int i, n = 4;
    if (!gp_need_core(1, 4, "GL_EXT_texture_lod_bias"))
        return;
    glGetFloatv(GL_MAX_TEXTURE_LOD_BIAS_EXT, &maxbias);
    if (maxbias < 2.0f)
        n = 3;                          /* +2 is past what this ICD allows */
    gp_extra(",\"max_lod_bias\":%.2f", (double)maxbias);
    gp_tol(0, 0);
    gp_frame(0, 0, 0, 0);
    glEnable(GL_TEXTURE_2D);
    mip_tex(GL_NEAREST_MIPMAP_NEAREST, GL_NEAREST);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    for (i = 0; i < n; i++) {
        glTexEnvf(GL_TEXTURE_FILTER_CONTROL_EXT, GL_TEXTURE_LOD_BIAS_EXT, b[i].bias);
        gp_rect_uv((GLfloat)(16 + 56 * i), 64, (GLfloat)(48 + 56 * i), 96, 0.5f, 0, 0, 1, 1);
    }
    glTexEnvf(GL_TEXTURE_FILTER_CONTROL_EXT, GL_TEXTURE_LOD_BIAS_EXT, 0.0f);
    glDisable(GL_TEXTURE_2D);
    gp_grab();
    for (i = 0; i < n; i++)
        level_check(b[i].what, 16 + 56 * i, 64, 32, b[i].lvl);
    gp_show();
}

/* ---- texgen -------------------------------------------------------------------------------------- */
/* 64x64 RGBA, 8x8-texel cells: cell (i, j) = (32i + 16, 32j + 16, 0x80) */
static void cells64(unsigned char *t)
{
    int x, y;
    for (y = 0; y < 64; y++)
        for (x = 0; x < 64; x++) {
            unsigned char *p = t + (y * 64 + x) * 4;
            p[0] = (unsigned char)(32 * (x / 8) + 16);
            p[1] = (unsigned char)(32 * (y / 8) + 16);
            p[2] = 0x80;
            p[3] = 0xff;
        }
}

/* a coordinate's cell (0..7) on a 64-texel texture, REPEAT or clamped to
 * [0,1); -1 within `margin` texels of a cell edge */
static int cell_of(double s, int repeat, double margin)
{
    double u, fr;
    if (repeat)
        s -= floor(s);
    else if (s < 0.0 || s >= 1.0)
        return -1;
    u = s * 64.0;
    fr = u / 8.0 - floor(u / 8.0 + 0.5);
    if (fabs(fr) * 8.0 < margin)
        return -1;
    return (int)floor(u / 8.0) & 7;
}

static void texgen_run(int proj)
{
    /* the planes as GL receives them (floats); s, t (and q) are affine in the
     * object position, interpolated, and (proj) divided per fragment */
    static const GLfloat S[4] = { 0.004f, 0.001f, 0.0f, -0.05f }, Tp[4] = { -0.0008f, 0.0035f, 0.2f, 0.02f };
    static const GLfloat S2[4] = { 0.0035f, 0.0f, 0.0f, 0.1f }, T2[4] = { 0.0f, 0.0034f, 0.0f, 0.12f },
                         Q2[4] = { 0.0015f, 0.0008f, 0.0f, 0.8f };
    static unsigned char t[64 * 64 * 4];
    double ps[4], pt[4], pq[4], s, tt, q;
    int k, x, y, ci, cj, tq;
    cells64(t);
    for (k = 0; k < 4; k++) {
        ps[k] = proj ? S2[k] : S[k];
        pt[k] = proj ? T2[k] : Tp[k];
        pq[k] = Q2[k];
    }
    gp_frame(0, 0, 0, 0);
    glEnable(GL_TEXTURE_2D);
    gp_tex2d(64, 64, t, GL_NEAREST, GL_NEAREST, proj ? gp_clamp() : GL_REPEAT);
    tq = gp_tex_quant(GL_TEXTURE_2D);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGenfv(GL_S, GL_OBJECT_PLANE, proj ? S2 : S);
    glTexGenfv(GL_T, GL_OBJECT_PLANE, proj ? T2 : Tp);
    glEnable(GL_TEXTURE_GEN_S);
    glEnable(GL_TEXTURE_GEN_T);
    if (proj) {
        glTexGeni(GL_Q, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
        glTexGenfv(GL_Q, GL_OBJECT_PLANE, Q2);
        glEnable(GL_TEXTURE_GEN_Q);
    }
    gp_rect(16, 16, 240, 240, 0.5f);
    glDisable(GL_TEXTURE_GEN_S);
    glDisable(GL_TEXTURE_GEN_T);
    glDisable(GL_TEXTURE_GEN_Q);
    glDisable(GL_TEXTURE_2D);
    gp_tol(2 + tq, 2 + tq);
    gp_grab();
    for (y = 17; y < 239; y += 2)
        for (x = 17; x < 239; x += 2) {
            s = gpm_plane(ps, x + 0.5, y + 0.5, 0.5);
            tt = gpm_plane(pt, x + 0.5, y + 0.5, 0.5);
            if (proj) {
                q = gpm_plane(pq, x + 0.5, y + 0.5, 0.5);
                s /= q;
                tt /= q;
            }
            ci = cell_of(s, !proj, 0.3);
            cj = cell_of(tt, !proj, 0.3);
            if (ci < 0 || cj < 0)
                continue;
            gp_check_rgb(proj ? "texgen S, T, Q OBJECT_LINEAR: the cell at (s/q, t/q)"
                              : "texgen S, T OBJECT_LINEAR: the cell at (s, t)",
                         x, y, 32 * ci + 16, 32 * cj + 16, 0x80);
        }
    gp_show();
}

void gpt_texgen_obj(void)
{
    texgen_run(0);
}

void gpt_texgen_proj(void)
{
    texgen_run(1);
}

/* ---- compressed textures ------------------------------------------------------------------------- */
/* the alpha of a texture: 1 = the framebuffer's own (8 bits or more), 2 =
 * through COMBINE (RGB = white primary, ALPHA = texture) and SRC_ALPHA/ZERO
 * blending onto black - the colour IS the alpha; 0 = no route */
static int alpha_route(void)
{
    if (gp.abits >= 8)
        return 1;
    if (gp_has("GL_ARB_texture_env_combine") || gp_has("GL_EXT_texture_env_combine") ||
        gp_version_at_least(1, 3))
        return 2;
    return 0;
}

/* a 32x32 texture of `fmt` from `data` (`size` bytes), 4 px a texel at
 * (0,0); texel(x, y) is the reference 0xAARRGGBB; has_alpha: check alpha too */
static void compressed_run(GLenum fmt, const unsigned char *data, int size,
                           unsigned (*texel)(const unsigned char *, int, int, int), int arg,
                           int has_alpha, const char *what)
{
    char wa[160];
    GLuint t = 0;
    unsigned v;
    int x, y, k, route = has_alpha ? alpha_route() : 0;
    gp_frame(0, 0, 0, 0);
    glGenTextures(1, &t);
    gp_track_tex(t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glCompressedTexImage2DARB(GL_TEXTURE_2D, 0, fmt, 32, 32, 0, size, data);
    glEnable(GL_TEXTURE_2D);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    gp_rect_uv(0, 0, 128, 128, 0.5f, 0, 0, 1, 1);
    if (route == 2) {
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE_ARB);
        glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB_ARB, GL_REPLACE);
        glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_RGB_ARB, GL_PRIMARY_COLOR_ARB);
        glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_RGB_ARB, GL_SRC_COLOR);
        glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_ALPHA_ARB, GL_REPLACE);
        glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_ALPHA_ARB, GL_TEXTURE);
        glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_ALPHA_ARB, GL_SRC_ALPHA);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ZERO);
        glColor4f(1, 1, 1, 1);
        gp_rect_uv(128, 0, 256, 128, 0.5f, 0, 0, 1, 1);
        glDisable(GL_BLEND);
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    }
    glDisable(GL_TEXTURE_2D);
    gp_tol(4, 12);
    gp_grab();
    _snprintf(wa, sizeof wa - 1, "%s alpha%s", what, route == 2 ? " (as colour, through COMBINE)" : "");
    wa[sizeof wa - 1] = 0;
    for (y = 0; y < 32; y++)
        for (x = 0; x < 32; x++)
            for (k = 1; k <= 2; k++) {
                v = texel(data, arg, x, y);
                gp_check_rgb(what, 4 * x + k, 4 * y + k, (int)(v >> 16 & 255), (int)(v >> 8 & 255),
                             (int)(v & 255));
                if (route == 1)
                    gp_check_alpha(wa, 4 * x + k, 4 * y + k, (int)(v >> 24));
                else if (route == 2)
                    gp_check_rgb(wa, 128 + 4 * x + k, 4 * y + k, (int)(v >> 24), (int)(v >> 24),
                                 (int)(v >> 24));
            }
    if (has_alpha && !route)
        gp_extra(",\"parts_skipped\":\"alpha: no destination alpha and no texture_env_combine\"");
    gp_show();
}

/* DXT: 32x32 = 8x8 blocks, made from the generator with both colour orders
 * and (DXT5) both alpha modes */
static int dxt_make(unsigned char *d, int fmt)
{
    int blk = fmt <= 2 ? 8 : 16, n = 64, i;
    unsigned s = 12345u + (unsigned)fmt;
    for (i = 0; i < n * blk; i++)
        d[i] = (unsigned char)gpm_lcg(&s);
    for (i = 0; i < n; i++) {
        unsigned char *b = d + i * blk, *col = blk == 8 ? b : b + 8, tmp;
        unsigned c0 = col[0] | col[1] << 8, c1 = col[2] | col[3] << 8;
        if (((i & 1) != 0) != (c0 > c1)) {
            tmp = col[0]; col[0] = col[2]; col[2] = tmp;
            tmp = col[1]; col[1] = col[3]; col[3] = tmp;
        }
        if (fmt == 5 && (((i >> 1) & 1) != 0) != (b[0] > b[1])) {
            tmp = b[0]; b[0] = b[1]; b[1] = tmp;
        }
    }
    return n * blk;
}

static unsigned dxt_ref(const unsigned char *d, int fmt, int x, int y)
{
    int blk = fmt <= 2 ? 8 : 16;
    return gpm_dxt_texel(d + ((y / 4) * 8 + x / 4) * blk, fmt, x & 3, y & 3);
}

static void s3tc_run(int fmt, GLenum glfmt, const char *what)
{
    static unsigned char d[1024];
    int n;
    if (!gp_need("GL_ARB_texture_compression") || !gp_need("GL_EXT_texture_compression_s3tc") ||
        !gp_need_fn((const void *)gpgl.p_glCompressedTexImage2DARB, "glCompressedTexImage2DARB"))
        return;
    n = dxt_make(d, fmt);
    compressed_run(glfmt, d, n, dxt_ref, fmt, fmt > 2, what);
}

void gpt_s3tc_dxt1(void)
{
    s3tc_run(1, GL_COMPRESSED_RGB_S3TC_DXT1_EXT, "DXT1 RGB: every texel against the reference decode");
}

void gpt_s3tc_dxt3(void)
{
    s3tc_run(3, GL_COMPRESSED_RGBA_S3TC_DXT3_EXT, "DXT3: every texel against the reference decode");
}

void gpt_s3tc_dxt5(void)
{
    s3tc_run(5, GL_COMPRESSED_RGBA_S3TC_DXT5_EXT, "DXT5: every texel against the reference decode");
}

/* FXT1: 32x32 = 4 x 8 blocks of 8x4, alternately CC_HI and CC_CHROMA */
static unsigned fxt1_ref(const unsigned char *d, int unused, int x, int y)
{
    (void)unused;
    return gpm_fxt1_texel(d + ((y / 4) * 4 + x / 8) * 16, x & 7, y & 3);
}

void gpt_fxt1(void)
{
    static unsigned char d[512];
    unsigned s = 4242u;
    int i;
    if (!gp_need("GL_ARB_texture_compression") || !gp_need("GL_3DFX_texture_compression_FXT1") ||
        !gp_need_fn((const void *)gpgl.p_glCompressedTexImage2DARB, "glCompressedTexImage2DARB"))
        return;
    for (i = 0; i < 512; i++)
        d[i] = (unsigned char)gpm_lcg(&s);
    for (i = 0; i < 32; i++) {
        unsigned char *b = d + i * 16;
        if (i & 1)
            b[15] = (unsigned char)((b[15] & 0x1f) | 0x40);     /* bits 125..127 = 0,1,0: CC_CHROMA */
        else
            b[15] &= 0x3f;                                      /* bits 126, 127 = 0: CC_HI */
    }
    compressed_run(GL_COMPRESSED_RGB_FXT1_3DFX, d, 512, fxt1_ref, 0, 0,
                   "FXT1 CC_HI/CC_CHROMA: every texel against the reference decode");
}

/* ---- paletted textures ---------------------------------------------------------------------------- */
static void palette_make(unsigned char *pal, int seed)
{
    int i;
    for (i = 0; i < 256; i++) {
        pal[i * 4 + 0] = (unsigned char)(i * 37 + seed);
        pal[i * 4 + 1] = (unsigned char)(255 - i * 11 - seed);
        pal[i * 4 + 2] = (unsigned char)(i * 73 + 50 + seed * 3);
        pal[i * 4 + 3] = 255;
    }
}

static void paletted_run(int shared)
{
    static unsigned char pal[1024], pal2[1024], idx[256];
    const unsigned char *use;
    GLuint t = 0;
    int i, j, x, y;
    if (!gp_need("GL_EXT_paletted_texture") ||
        (shared && !gp_need("GL_EXT_shared_texture_palette")) ||
        !gp_need_fn((const void *)gpgl.p_glColorTableEXT, "glColorTableEXT"))
        return;
    palette_make(pal, 0);
    palette_make(pal2, 91);
    for (j = 0; j < 16; j++)
        for (i = 0; i < 16; i++)
            idx[j * 16 + i] = (unsigned char)(i * 16 + j * 7 + 3);
    gp_frame(0, 0, 0, 0);
    glGenTextures(1, &t);
    gp_track_tex(t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glColorTableEXT(GL_TEXTURE_2D, GL_RGBA, 256, GL_RGBA, GL_UNSIGNED_BYTE, pal);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_COLOR_INDEX8_EXT, 16, 16, 0, GL_COLOR_INDEX,
                 GL_UNSIGNED_BYTE, idx);
    if (shared) {
        glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGBA, 256, GL_RGBA, GL_UNSIGNED_BYTE, pal2);
        glEnable(GL_SHARED_TEXTURE_PALETTE_EXT);
    }
    glEnable(GL_TEXTURE_2D);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    gp_rect_uv(0, 0, 128, 128, 0.5f, 0, 0, 1, 1);
    glDisable(GL_TEXTURE_2D);
    if (shared)
        glDisable(GL_SHARED_TEXTURE_PALETTE_EXT);
    use = shared ? pal2 : pal;
    gp_tol(3, 3);
    gp_grab();
    for (j = 0; j < 16; j++)
        for (i = 0; i < 16; i++) {
            const unsigned char *c = use + idx[j * 16 + i] * 4;
            TEXEL_PIXELS(0, 0, 128, 128, 16, i, j, 3, x, y)
                gp_check_rgb(shared ? "shared palette overrides the texture's"
                                    : "COLOR_INDEX8 through the texture's palette",
                             x, y, c[0], c[1], c[2]);
        }
    gp_show();
}

void gpt_paletted(void)
{
    paletted_run(0);
}

void gpt_paletted_shared(void)
{
    paletted_run(1);
}
