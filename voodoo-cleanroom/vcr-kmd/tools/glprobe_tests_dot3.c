/*
 * glprobe_tests_dot3.c - ARB_texture_env_dot3 (core in GL 1.3), alone and in
 * DOOM 3's ARB interaction.
 *
 * The rule (the ARB_texture_env_dot3 specification; glprobe_math.h gpm_dot3):
 *     DOT3_RGB / DOT3_RGBA = 4 * ((a.r - 0.5)(b.r - 0.5) + (a.g - 0.5)(b.g - 0.5)
 *                                 + (a.b - 0.5)(b.b - 0.5)),
 * placed in R, G and B (and A for DOT3_RGBA), times RGB_SCALE (1, 2, 4), clamped
 * to [0,1] - the alpha copy of DOT3_RGBA times ALPHA_SCALE (GL 1.3 section
 * 3.8.13 scales the RGB and ALPHA results separately; the reference agrees). EXT_texture_env_dot3 differs (it ignores the scale), so only the ARB
 * tokens are used and only the ARB extension (or GL 1.3) gates the tests.
 *
 * What our ICD (0.1.93) does, and so what each test can expect of it (CHANGELOG
 * 0.1.93; fxdoom3.h) - under RETROGL_EMULATE (doom3*.exe, or "all"):
 *   - DOOM 3's bump pass ONLY: unit 1 = COMBINE DOT3_RGBA of a CUBE texture and
 *     PREVIOUS, unit 0 = a 2D texture - exact when unit 0 is PALETTED (the
 *     palette is replaced, per draw, by the DOT3 of each entry, in a 6-bit
 *     palette alpha, ARGB 6666) and the light vector is CONSTANT over the draw;
 *     one palette per draw otherwise (an approximation);
 *   - every other DOT3 use (texture x primary colour, DOT3 on unit 0) is DROPPED.
 * So: dot3_primary and dot3_rgba (texture x primary) must be exact on a real GL
 * and are NOT_DRAWN on our ICD; dot3_tex2 and dot3_doom3 draw DOOM 3's shape
 * with one constant light per draw and must match GL's formula within the
 * 6-bit palette's tolerance (DOT3_TOL below); their _varying twins put a light
 * vector on every vertex of one draw and are INFORMATIONAL (status "info", max
 * and mean error reported, never a failure).
 * A "draw" is what the ICD gives ONE palette: one tnl pipeline run (fxvb.c
 * fxCheckTexSizes -> fxsetup.c fxd3PaletteForDraw, the mean light of the run's
 * vertices). DOOM 3 makes one per surface - glDrawElements over the surface's
 * own arrays - and so does every cell here (cells_draw). Sixteen glBegin/glEnd
 * pairs with no state change between them are ONE run in Mesa 6.2's tnl, one
 * palette (the mean light's) for sixteen lights - wrong in nearly every cell on
 * the card, and it would read as an ICD regression (found with the review of
 * 2026-12-16; predicted from the ICD's rule, never drawn on the card).
 * glprobe_mesaref.sh counts each DOT3 test's pipeline runs on the ICD's own
 * core: 16 a bump pass (evidence/glprobe_1216/mesa622_oldexe_ab: the old
 * glprobe drew 1 run of 64 vertices).
 * The cases the ICD's later builds made their own (0.1.93 r7-r10):
 *   dot3_tex2_rgb8 - the normalization cube uploaded as DOOM 3 uploads it,
 *     internal format GL_RGB8 from RGBA bytes: 0.1.93 stored those faces
 *     garbled (r10's fxcm_store fix); dot3_doom3 uses that upload too;
 *   dot3_ambient - DOOM 3's AMBIENT cube (one colour on every face) with
 *     constant vectors and with per-vertex vectors that agree: the light is
 *     one texel, so GL's DOT3 is exact (r8 classifies the cube "one term per
 *     draw", FXCM_KIND_CONST);
 *   dot3_ambient_spread - the same cube with per-vertex vectors that DISAGREE
 *     (a skinned model around an ambient light): still one texel, still exact
 *     in GL. ICD 0.1.93 r10 under RETROGL_DOT3=vertex gives such a draw a FLAT
 *     palette (fxsetup.c fxd3PaletteForDraw: fxd3_coherent fails), which drops
 *     the bump detail - right for the normalization cube, wrong for a
 *     one-colour cube; =draw is exact there. Its own row, so a failure there
 *     leaves dot3_ambient's verdict readable;
 *   dot3_flatmap - DOOM 3's flat normal map, never palettized: the ICD draws
 *     it untextured with the per-vertex term (r7, RETROGL_DOT3=vertex), exact
 *     for the flat map (the term max(0, z/|v|) is within 1 of GL's DOT3 of the
 *     texel for every light here); NOT_DRAWN under RETROGL_DOT3=draw.
 */
#include "glprobe.h"

#define BG_R 0x10
#define BG_G 0x20
#define BG_B 0x30
#define BG_A 0x5a

/* The exact band of a constant-light DOOM 3 draw: one 6-bit palette step is
 * 255/63 = 4.05 in 8-bit units, and RETROGL_DOT3=vertex (the default) DOUBLES
 * a palette ratio stored halved, so its rounding reaches two steps - 8.1 - plus
 * one for the 8-bit per-vertex term: 9. A real GL lands within 1 or 2; the
 * entry's max_err says which. The approx band: 24. */
#define DOT3_TOL 9
#define DOT3_APPROX 24

/* ---- the gate ---------------------------------------------------------------------------- */
static int dot3_need(void)
{
    if (!gp_need_core(1, 3, "GL_ARB_texture_env_dot3"))
        return 0;
    if (!gp_has("GL_ARB_texture_env_combine") && !gp_has("GL_EXT_texture_env_combine") &&
        !gp_need_core(1, 3, "GL_ARB_texture_env_combine"))
        return 0;
    return 1;
}

static int cube_ok(void)
{
    if (gp_has("GL_ARB_texture_cube_map") || gp_has("GL_EXT_texture_cube_map"))
        return 1;
    return gp_need_core(1, 3, "GL_ARB_texture_cube_map");
}

/* ---- the normal map: 8 x 8 normals, each tilted differently -------------------------------- */
#define NM 8
static unsigned char g_nm[NM * NM][3];

static void make_normals(void)
{
    int i, j;
    for (j = 0; j < NM; j++)
        for (i = 0; i < NM; i++) {
            double v[3], n[3];
            v[0] = (i - 3.5) * 0.17;
            v[1] = (j - 3.5) * 0.17;
            v[2] = 1.0;
            gpm_normalize(v, n);
            gpm_encode_vec(n, g_nm[j * NM + i]);
        }
}

/* the normal map as a texture on the current unit: COLOR_INDEX8 through the
 * SHARED palette (DOOM 3's image_useNormalCompression 1 - what our ICD's DOT3
 * draw needs) when the ICD has both paletted extensions, RGBA8 otherwise.
 * Returns 1 = paletted. Both listed and no glColorTableEXT is the ICD
 * advertising what it lacks - the test FAILS (gp_need_fn) and goes on with the
 * RGBA8 map; it never quietly takes the other path. */
static int normal_map_texture(void)
{
    static unsigned char pal[256 * 4], idx[NM * NM], rgba[NM * NM * 4];
    GLuint t = 0;
    int k, paletted = gp_has("GL_EXT_paletted_texture") && gp_has("GL_EXT_shared_texture_palette") &&
                      gp_need_fn((const void *)gpgl.p_glColorTableEXT, "glColorTableEXT");
    glGenTextures(1, &t);
    gp_track_tex(t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, (GLint)gp_clamp());
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, (GLint)gp_clamp());
    if (paletted) {
        memset(pal, 0, sizeof pal);
        for (k = 0; k < NM * NM; k++) {
            pal[k * 4 + 0] = g_nm[k][0];
            pal[k * 4 + 1] = g_nm[k][1];
            pal[k * 4 + 2] = g_nm[k][2];
            pal[k * 4 + 3] = 255;
            idx[k] = (unsigned char)k;
        }
        glColorTableEXT(GL_SHARED_TEXTURE_PALETTE_EXT, GL_RGBA, 256, GL_RGBA, GL_UNSIGNED_BYTE, pal);
        glEnable(GL_SHARED_TEXTURE_PALETTE_EXT);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_COLOR_INDEX8_EXT, NM, NM, 0, GL_COLOR_INDEX,
                     GL_UNSIGNED_BYTE, idx);
    } else {
        for (k = 0; k < NM * NM; k++) {
            rgba[k * 4 + 0] = g_nm[k][0];
            rgba[k * 4 + 1] = g_nm[k][1];
            rgba[k * 4 + 2] = g_nm[k][2];
            rgba[k * 4 + 3] = 255;
        }
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, NM, NM, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    }
    return paletted;
}

/* ---- DOOM 3's generated flat normal map (R_FlatNormalImage: every texel 128, 128, 255,
 * 255 - with image_useNormalCompression 1, red in R) - a 2 x 2 image DOOM 3 does NOT
 * palettize, uploaded as its internal format GL_RGB8 from RGBA bytes ------------------------ */
static const unsigned char FLAT_N[3] = { 128, 128, 255 };

static void flat_normal_texture(void)
{
    static const unsigned char px[2 * 2 * 4] = { 128, 128, 255, 255, 128, 128, 255, 255,
                                                 128, 128, 255, 255, 128, 128, 255, 255 };
    GLuint t = 0;
    glGenTextures(1, &t);
    gp_track_tex(t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB8, 2, 2, 0, GL_RGBA, GL_UNSIGNED_BYTE, px);
}

/* ---- the cube maps on unit 1 ----------------------------------------------------------------- */
#define NC 32
/* DOOM 3's AMBIENT cube (R_AmbientNormalImage): every texel of every face is
 * tr.ambientLightVector x 255, truncated to a byte as idImage's (byte) cast does:
 * (0.5, 0.5 - 0.385, 0.8925) -> 127, 29, 227. One colour on all six faces, so the
 * light is the SAME whatever the vector - GL's DOT3 is exact with any per-vertex
 * vectors, and our ICD classifies it FXCM_KIND_CONST ("one term per draw"). */
#define AMB_N 16
static const unsigned char AMB[3] = { 127, 29, 227 };

enum { CUBE_NORM_RGBA8, CUBE_NORM_RGB8, CUBE_AMBIENT };

/* the cube on the current unit, LINEAR, CLAMP_TO_EDGE:
 *   CUBE_NORM_RGBA8 - the normalization cube (32 x 32 a face) as GL_RGBA8;
 *   CUBE_NORM_RGB8  - the same texels the way DOOM 3 uploads it: internal format
 *                     GL_RGB8 from RGBA bytes (idImage::GenerateCubeImage: RGBA data,
 *                     the format SelectInternalFormat picks for an all-255 alpha) -
 *                     0.1.93 stored such faces garbled (the r10 fix, fxcm_store);
 *   CUBE_AMBIENT    - the ambient cube, 16 x 16 a face, GL_RGB8 from RGBA bytes. */
static void cube_texture(int which)
{
    static unsigned char px[NC * NC * 4];
    GLuint t = 0;
    int f, i, j, n = which == CUBE_AMBIENT ? AMB_N : NC;
    glGenTextures(1, &t);
    gp_track_tex(t);
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARB, t);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_WRAP_S, (GLint)gp_clamp());
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_WRAP_T, (GLint)gp_clamp());
    for (f = 0; f < 6; f++) {
        for (j = 0; j < n; j++)
            for (i = 0; i < n; i++) {
                unsigned char *p = px + (j * n + i) * 4;
                if (which == CUBE_AMBIENT)
                    memcpy(p, AMB, 3);
                else
                    gpm_normcube_texel(f, n, i, j, p);
                p[3] = 255;
            }
        glTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0,
                     which == CUBE_NORM_RGBA8 ? GL_RGBA8 : GL_RGB8, n, n, 0, GL_RGBA,
                     GL_UNSIGNED_BYTE, px);
    }
}

/* the cube's value along d: LINEAR on one face (CLAMP_TO_EDGE), the 8-bit
 * result the combiner sees. 0 = too near a face boundary or a face's edge
 * (where a seamless implementation would blend across faces). */
static int cube_lookup(const double d[3], unsigned char out[3])
{
    static unsigned char face[NC * NC * 3];
    static int built = -1;
    double s, t, margin, o[3];
    int f = gpm_cube_face(d[0], d[1], d[2], &s, &t, &margin), i, j, k;
    if (margin < 0.01 || s * NC < 1.5 || s * NC > NC - 1.5 || t * NC < 1.5 || t * NC > NC - 1.5)
        return 0;
    if (built != f) {
        for (j = 0; j < NC; j++)
            for (i = 0; i < NC; i++)
                gpm_normcube_texel(f, NC, i, j, face + (j * NC + i) * 3);
        built = f;
    }
    gpm_bilinear(face, NC, 3, s, t, o);
    for (k = 0; k < 3; k++)
        out[k] = (unsigned char)gpm_u8(o[k]);
    return 1;
}

/* a light direction through the CENTRE of texel (i, j) of the +Z face, times
 * k: LINEAR there is that texel alone, so the expected value is exact */
static void light_through(int i, int j, double k, double L[3])
{
    gpm_cube_dir(4, NC, i, j, L);
    L[0] *= k;
    L[1] *= k;
    L[2] *= k;
}

/* ---- COMBINE setup ---------------------------------------------------------------------------- */
static void combine_dot3(GLenum mode, GLenum src0, GLenum src1, float scale)
{
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB_ARB, (GLint)mode);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_RGB_ARB, (GLint)src0);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE1_RGB_ARB, (GLint)src1);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_RGB_ARB, GL_SRC_COLOR);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND1_RGB_ARB, GL_SRC_COLOR);
    glTexEnvf(GL_TEXTURE_ENV, GL_RGB_SCALE_ARB, scale);
    glTexEnvf(GL_TEXTURE_ENV, GL_ALPHA_SCALE, 1.0f);
    /* DOT3_RGB leaves alpha to COMBINE_ALPHA: the primary colour's */
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_ALPHA_ARB, GL_REPLACE);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_ALPHA_ARB, GL_PRIMARY_COLOR_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_ALPHA_ARB, GL_SRC_ALPHA);
}

/* ---- dot3_primary / dot3_rgba: texture x primary colour ------------------------------------------ */
/* the light vectors, as the primary colour (the vertex colour encodes them) */
static const double LP[4][3] = { { 0.3, 0.2, 0.9 }, { -0.6, 0.1, 0.5 }, { 0.1, -0.7, 0.35 },
                                 { 0.2, 0.3, -0.9 } };     /* the last faces away: clamped to 0 */

static void primary_run(GLenum mode, int with_alpha)
{
    static const float scales[3] = { 1.0f, 2.0f, 4.0f };
    unsigned char L8[4][3];
    int c, r, i, j, x, y, drawn_any = 0;
    if (!dot3_need())
        return;
    make_normals();
    for (r = 0; r < 4; r++) {
        double n[3];
        gpm_normalize(LP[r], n);
        gpm_encode_vec(n, L8[r]);
    }
    gp_tol(2, 8);
    gp_frame(BG_R / 255.0f, BG_G / 255.0f, BG_B / 255.0f, BG_A / 255.0f);
    glEnable(GL_TEXTURE_2D);
    {
        unsigned char rgba[NM * NM * 4];
        int k;
        for (k = 0; k < NM * NM; k++) {
            rgba[k * 4 + 0] = g_nm[k][0];
            rgba[k * 4 + 1] = g_nm[k][1];
            rgba[k * 4 + 2] = g_nm[k][2];
            rgba[k * 4 + 3] = 255;
        }
        gp_tex2d(NM, NM, rgba, GL_NEAREST, GL_NEAREST, gp_clamp());
    }
    /* columns: RGB_SCALE 1, 2, 4; rows: the four lights; cells 72 x 56 (9 x 7 px a texel) */
    for (c = 0; c < 3; c++) {
        combine_dot3(mode, GL_TEXTURE, GL_PRIMARY_COLOR_ARB, scales[c]);
        for (r = 0; r < 4; r++) {
            glColor4ub(L8[r][0], L8[r][1], L8[r][2], (GLubyte)(0x40 + 0x30 * r));
            gp_rect_uv((GLfloat)(8 + 82 * c), (GLfloat)(8 + 62 * r), (GLfloat)(80 + 82 * c),
                       (GLfloat)(64 + 62 * r), 0.5f, 0, 0, 1, 1);
        }
    }
    glDisable(GL_TEXTURE_2D);
    gp_grab();
    for (c = 0; c < 3 && !drawn_any; c++)
        for (r = 0; r < 4; r++)
            if (!gp_region_is(8 + 82 * c, 8 + 62 * r, 80 + 82 * c, 64 + 62 * r, BG_R, BG_G, BG_B, -1, 1))
                drawn_any = 1;
    if (!drawn_any) {
        gp_not_drawn("every DOT3 cell is the background - the ICD dropped the draws (our ICD "
                     "draws only DOOM 3's DOT3 shape: unit 1 = DOT3_RGBA of a cube map and PREVIOUS)");
        gp_show();
        return;
    }
    for (c = 0; c < 3; c++)
        for (r = 0; r < 4; r++)
            for (j = 0; j < NM; j++)
                for (i = 0; i < NM; i++) {
                    int d = gpm_dot3_u8(g_nm[j * NM + i], L8[r], (int)scales[c]);
                    /* DOT3_RGBA puts the dot in alpha too, and the alpha result is then
                     * multiplied by ALPHA_SCALE (1 here), not RGB_SCALE (GL 1.3 section
                     * 3.8.13: "The RGB and ALPHA results of the texture function are then
                     * multiplied by the values of RGB_SCALE and ALPHA_SCALE, respectively")
                     * - what the reference GL does; DOT3_RGB leaves alpha to COMBINE_ALPHA */
                    int a = with_alpha ? gpm_dot3_u8(g_nm[j * NM + i], L8[r], 1) : 0x40 + 0x30 * r;
                    for (y = 8 + 62 * r + 7 * j + 1; y < 8 + 62 * r + 7 * j + 6; y += 2)
                        for (x = 8 + 82 * c + 9 * i + 1; x < 8 + 82 * c + 9 * i + 8; x += 2)
                            gp_check_rgba(with_alpha ? "DOT3_RGBA (texture, primary): the dot in R, G, B "
                                                       "and A" :
                                          "DOT3_RGB (texture, primary) x RGB_SCALE, alpha = primary",
                                          x, y, d, d, d, a);
                }
    gp_show();
}

void gpt_dot3_primary(void)
{
    primary_run(GL_DOT3_RGB_ARB, 0);
}

void gpt_dot3_rgba(void)
{
    primary_run(GL_DOT3_RGBA_ARB, 1);
}

/* ---- DOOM 3's bump pass: unit 0 the normal map, unit 1 DOT3_RGBA(cube, PREVIOUS) ---------------- */
/* the state of draw_arb.cpp's bump pass on unit 1 (texture 0 = the bump map
 * through MODULATE, colour white; texture 1 = the normalization cube, or the
 * ambient cube for an ambient light). flat = DOOM 3's generated flat normal map
 * (never paletted) instead of the 8 x 8 bumpy one; cube = CUBE_*. */
static void bump_units_begin(int flat, int cube, int *paletted)
{
    glColor4f(1, 1, 1, 1);
    glActiveTextureARB(GL_TEXTURE0_ARB);
    glEnable(GL_TEXTURE_2D);
    if (flat) {
        flat_normal_texture();
        *paletted = 0;
    } else {
        *paletted = normal_map_texture();
    }
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    glActiveTextureARB(GL_TEXTURE1_ARB);
    glEnable(GL_TEXTURE_CUBE_MAP_ARB);
    cube_texture(cube);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB_ARB, GL_DOT3_RGBA_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_RGB_ARB, GL_TEXTURE);
    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE1_RGB_ARB, GL_PREVIOUS_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_RGB_ARB, GL_SRC_COLOR);
    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND1_RGB_ARB, GL_SRC_COLOR);
    glTexEnvf(GL_TEXTURE_ENV, GL_RGB_SCALE_ARB, 1.0f);
    glTexEnvf(GL_TEXTURE_ENV, GL_ALPHA_SCALE, 1.0f);
    glActiveTextureARB(GL_TEXTURE0_ARB);
}

static void bump_units_end(void)
{
    glActiveTextureARB(GL_TEXTURE1_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    glDisable(GL_TEXTURE_CUBE_MAP_ARB);
    glActiveTextureARB(GL_TEXTURE0_ARB);
    glDisable(GL_TEXTURE_2D);
    if (gp_has("GL_EXT_shared_texture_palette"))
        glDisable(GL_SHARED_TEXTURE_PALETTE_EXT);
}

/* one vertex of a bump draw: the normal map's (s, t) on unit 0, the light
 * vector on unit 1 */
static void bump_vertex(double x, double y, double s, double t, const double L[3])
{
    glMultiTexCoord2fARB(GL_TEXTURE0_ARB, (GLfloat)s, (GLfloat)t);
    glMultiTexCoord3fARB(GL_TEXTURE1_ARB, (GLfloat)L[0], (GLfloat)L[1], (GLfloat)L[2]);
    glVertex3f((GLfloat)x, (GLfloat)y, 0.5f);
}

/* the sixteen constant lights (one per cell, one draw each): through texel
 * centres of the +Z face, |sc|, |tc| <= 0.6 (the light at least 50 degrees
 * above the surface), lengths 0.3 to 40 - DOOM 3's vectors are unnormalised */
static void cell_light(int c, double L[3])
{
    static const int ij[16][2] = { { 16, 16 }, { 9, 13 }, { 22, 12 }, { 15, 24 }, { 26, 19 },
                                   { 6, 21 }, { 12, 6 }, { 20, 26 }, { 18, 9 }, { 7, 8 },
                                   { 25, 25 }, { 11, 19 }, { 23, 17 }, { 14, 10 }, { 8, 15 },
                                   { 19, 6 } };
    static const double k[4] = { 1.0, 0.3, 7.5, 40.0 };
    light_through(ij[c][0], ij[c][1], k[c & 3], L);
}

/* the expected DOT3 alpha of normal-map texel n under the light L (vector),
 * or -1 when the lookup is too near a boundary to say */
static int bump_expect(int n, const double L[3])
{
    unsigned char l8[3];
    if (!cube_lookup(L, l8))
        return -1;
    return gpm_dot3_u8(g_nm[n], l8, 1);
}

#define CELL(c, x0, y0) int x0 = 8 + 62 * ((c) & 3), y0 = 8 + 62 * ((c) >> 2)

/* the gate of every test that draws cells (cells_draw: client arrays on two
 * units) or the bump pass's immediate-mode light vectors */
static int bump_need(void)
{
    return dot3_need() && cube_ok() && gp_need_units(2) &&
           gp_need_fn((const void *)gpgl.p_glMultiTexCoord3fARB, "glMultiTexCoord3fARB") &&
           gp_need_fn((const void *)gpgl.p_glClientActiveTextureARB, "glClientActiveTextureARB") &&
           gp_need_bits("destination alpha", gp.abits, 1);
}

/* ---- the 16 cells of a pass, ONE draw each - DOOM 3's shape ---------------------------------
 * 56 x 56 a cell (7 px a normal-map texel). DOOM 3 draws every surface of every
 * interaction pass as ONE glDrawElements(GL_TRIANGLES) over the surface's own
 * arrays (RB_DrawElementsWithCounters; draw_arb.cpp's bump pass points unit 1's
 * coordinates, three floats a vertex, at the surface's light vectors). So each
 * cell is its own 4-vertex array - position and unit 0's (s, t) interleaved,
 * the light vectors packed apart - with its own pointers and its own
 * glDrawElements of 6 indices: one tnl pipeline run, so ONE DOT3 palette, per
 * cell on our ICD. Corner k of cell c (k = 0..3: (x0, y0), (x0 + 56, y0),
 * (x0 + 56, y0 + 56), (x0, y0 + 56), unit 0 (0,0) (1,0) (1,1) (0,1)) carries
 * the light vector Lk[c][k] on unit 1; Lk NULL = no unit-1 array (the
 * interaction's passes A and C). */
typedef struct {
    GLfloat x, y, z, s, t;
} cellvtx;

static void cells_draw(double (*Lk)[4][3])
{
    static const GLuint idx[6] = { 0, 1, 2, 0, 2, 3 };
    static const int cx[4] = { 0, 1, 1, 0 }, cy[4] = { 0, 0, 1, 1 };
    static cellvtx v[16][4];            /* every cell its own memory, as every surface has */
    static GLfloat lv[16][4][3];
    int c, k, m;
    for (c = 0; c < 16; c++) {
        CELL(c, x0, y0);
        for (k = 0; k < 4; k++) {
            v[c][k].x = (GLfloat)(x0 + 56 * cx[k]);
            v[c][k].y = (GLfloat)(y0 + 56 * cy[k]);
            v[c][k].z = 0.5f;
            v[c][k].s = (GLfloat)cx[k];
            v[c][k].t = (GLfloat)cy[k];
            for (m = 0; m < 3; m++)
                lv[c][k][m] = Lk ? (GLfloat)Lk[c][k][m] : 0.0f;
        }
    }
    glEnableClientState(GL_VERTEX_ARRAY);
    glClientActiveTextureARB(GL_TEXTURE0_ARB);
    glEnableClientState(GL_TEXTURE_COORD_ARRAY);
    if (Lk) {
        glClientActiveTextureARB(GL_TEXTURE1_ARB);
        glEnableClientState(GL_TEXTURE_COORD_ARRAY);
    }
    for (c = 0; c < 16; c++) {
        glVertexPointer(3, GL_FLOAT, sizeof(cellvtx), &v[c][0].x);
        glClientActiveTextureARB(GL_TEXTURE0_ARB);
        glTexCoordPointer(2, GL_FLOAT, sizeof(cellvtx), &v[c][0].s);
        if (Lk) {
            glClientActiveTextureARB(GL_TEXTURE1_ARB);
            glTexCoordPointer(3, GL_FLOAT, 0, lv[c][0]);
        }
        glDrawElements(GL_TRIANGLES, 6, GL_UNSIGNED_INT, idx);
    }
    if (Lk) {
        glClientActiveTextureARB(GL_TEXTURE1_ARB);
        glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    }
    glClientActiveTextureARB(GL_TEXTURE0_ARB);
    glDisableClientState(GL_TEXTURE_COORD_ARRAY);
    glDisableClientState(GL_VERTEX_ARRAY);
}

/* the grab after a bump pass, and whether it was drawn at all */
static int bump_grab(int paletted, int flat)
{
    gp_grab();
    gp_extra(",\"unit0\":\"%s\"", flat ? "flat_rgb8" : paletted ? "paletted_shared" : "rgba8");
    if (gp_region_is(8, 8, 248, 248, BG_R, BG_G, BG_B, BG_A, 0)) {
        gp_not_drawn("the bump pass left destination alpha untouched everywhere - the ICD dropped "
                     "the DOT3 draws (RETROGL_DOT3=skip, or an unpaletted map under =draw)");
        gp_show();
        return 0;
    }
    return 1;
}

/* every pixel of cell c's normal-map texels (1 px inside each texel's edges)
 * against want(n) - n the texel's normal; want < 0 = not checkable */
static void bump_check_cell(int c, const char *what, int (*want)(int c, int n))
{
    int i, j, x, y, a;
    CELL(c, x0, y0);
    for (j = 0; j < NM; j++)
        for (i = 0; i < NM; i++) {
            a = want(c, j * NM + i);
            if (a < 0)
                continue;
            for (y = y0 + 7 * j + 1; y < y0 + 7 * j + 6; y++)
                for (x = x0 + 7 * i + 1; x < x0 + 7 * i + 6; x++)
                    gp_check_rgba(what, x, y, BG_R, BG_G, BG_B, a);
        }
}

static int want_cell_light(int c, int n)
{
    double L[3];
    cell_light(c, L);
    return bump_expect(n, L);
}

/* dot3_tex2 / dot3_tex2_rgb8: the bump pass, a constant light per draw, the
 * normalization cube uploaded as GL_RGBA8 or as DOOM 3 uploads it (GL_RGB8) */
static void tex2_run(int cube)
{
    double Lk[16][4][3];
    int paletted, c, k;
    if (!bump_need())
        return;
    make_normals();
    gp_tol(DOT3_TOL, DOT3_APPROX);
    gp_frame(BG_R / 255.0f, BG_G / 255.0f, BG_B / 255.0f, BG_A / 255.0f);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);     /* DOOM 3: alpha only */
    bump_units_begin(0, cube, &paletted);
    for (c = 0; c < 16; c++)
        for (k = 0; k < 4; k++)
            cell_light(c, Lk[c][k]);
    cells_draw(Lk);
    bump_units_end();
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    gp_extra(",\"cube\":\"%s\"", cube == CUBE_NORM_RGB8 ? "rgb8_from_rgba" : "rgba8");
    if (!bump_grab(paletted, 0))
        return;
    for (c = 0; c < 16; c++)
        bump_check_cell(c, cube == CUBE_NORM_RGB8 ?
                        "DOT3_RGBA(normalization cube stored GL_RGB8 as DOOM 3 uploads it, normal "
                        "map), constant light: alpha = GL's dot, colour masked" :
                        "DOT3_RGBA(normalization cube, normal map), constant light: alpha = GL's "
                        "dot, colour masked", want_cell_light);
    gp_show();
}

void gpt_dot3_tex2(void)
{
    tex2_run(CUBE_NORM_RGBA8);
}

void gpt_dot3_tex2_rgb8(void)
{
    tex2_run(CUBE_NORM_RGB8);
}

/* ---- dot3_ambient / dot3_ambient_spread: DOOM 3's AMBIENT cube ----------------------------------
 * One colour on every face, so GL's DOT3 is DOT3(N, AMB) for ANY light vector -
 * the per-vertex vectors of a draw need not agree. 16 cells, one draw each:
 *   dot3_ambient - cells 0-7 a CONSTANT vector (four directions near +Z, four
 *     lengths 0.3 to 40), cells 8-15 vectors that vary per vertex but AGREE
 *     (all within ~25 degrees of +Z: the mean of the normalised vectors is
 *     ~0.95 long);
 *   dot3_ambient_spread - every cell's four corners point +X, +Y, -X, -Y in
 *     turn (a 0.05 z keeps every interpolated vector off zero), lengths mixed:
 *     the mean of the normalised vectors is ~0.05 long - they DISAGREE.
 * Every texel must be DOT3(N, AMB) in both: under RETROGL_DOT3=vertex our ICD
 * (0.1.93 r10) builds a FLAT palette for a draw whose vectors disagree
 * (fxd3_coherent) - right for the normalization cube, where such a draw has no
 * one light direction, wrong here, where it has exactly one. */
static const double AMB_AGREE[4][3] = { { 0.3, 0.2, 1.0 }, { -0.25, 0.3, 1.0 }, { -0.3, -0.2, 1.0 },
                                        { 0.2, -0.35, 1.0 } };
static const double AMB_SPREAD[4][3] = { { 1.0, 0.0, 0.05 }, { 0.0, 1.0, 0.05 }, { -1.0, 0.0, 0.05 },
                                         { 0.0, -1.0, 0.05 } };
static const double AMB_LEN[4] = { 1.0, 0.3, 7.5, 40.0 };

static int want_ambient(int c, int n)
{
    (void)c;
    return gpm_dot3_u8(g_nm[n], AMB, 1);
}

static void ambient_vectors(int spread, double Lk[16][4][3])
{
    int c, k, m;
    for (c = 0; c < 16; c++)
        for (k = 0; k < 4; k++)
            for (m = 0; m < 3; m++) {
                if (spread)             /* disagreeing, rotated and scaled per cell */
                    Lk[c][k][m] = AMB_SPREAD[(k + c) & 3][m] * AMB_LEN[(c + 2 * k) & 3];
                else if (c < 8)         /* constant per draw */
                    Lk[c][k][m] = AMB_AGREE[c & 3][m] * AMB_LEN[(c >> 1) & 3];
                else                    /* varying per vertex, agreeing */
                    Lk[c][k][m] = AMB_AGREE[(k + c) & 3][m] * AMB_LEN[(k + c) & 3];
            }
}

static void ambient_run(int spread)
{
    double Lk[16][4][3];
    int paletted, c;
    if (!bump_need())
        return;
    make_normals();
    ambient_vectors(spread, Lk);
    gp_tol(DOT3_TOL, DOT3_APPROX);
    gp_frame(BG_R / 255.0f, BG_G / 255.0f, BG_B / 255.0f, BG_A / 255.0f);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);
    bump_units_begin(0, CUBE_AMBIENT, &paletted);
    cells_draw(Lk);
    bump_units_end();
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    gp_extra(",\"cube\":\"ambient_rgb8\",\"vectors\":\"%s\"", spread ? "disagree" : "constant_agree");
    if (!bump_grab(paletted, 0))
        return;
    for (c = 0; c < 16; c++)
        bump_check_cell(c, spread ? "ambient cube, per-vertex vectors that DISAGREE (the light is still "
                                    "one texel): alpha = DOT3(N, ambient)" :
                        c < 8 ? "ambient cube, a constant vector: alpha = DOT3(N, ambient)" :
                        "ambient cube, per-vertex vectors that agree: alpha = DOT3(N, ambient)",
                        want_ambient);
    gp_show();
}

void gpt_dot3_ambient(void)
{
    ambient_run(0);
}

void gpt_dot3_ambient_spread(void)
{
    ambient_run(1);
}

/* ---- dot3_flatmap: DOOM 3's generated FLAT normal map, unpaletted -------------------------------
 * DOOM 3 never palettizes its flat normal map (12 % of the bump draws on .124),
 * and with image_useNormalCompression 2 (its default) no map at all. Our ICD
 * draws such a DOT3 draw untextured with the per-vertex term (RETROGL_DOT3=vertex,
 * the r7 path): exact for the flat map - DOT3(128 128 255, L) - and dropped under
 * =draw (NOT_DRAWN there). Constant light per draw, the normalization cube as
 * DOOM 3 uploads it (GL_RGB8). */
static int want_flat(int c, int n)
{
    double L[3];
    unsigned char l8[3];
    (void)n;
    cell_light(c, L);
    if (!cube_lookup(L, l8))
        return -1;
    return gpm_dot3_u8(FLAT_N, l8, 1);
}

void gpt_dot3_flatmap(void)
{
    double Lk[16][4][3];
    int paletted, c, k;
    if (!bump_need())
        return;
    make_normals();
    gp_tol(2, DOT3_APPROX);
    gp_frame(BG_R / 255.0f, BG_G / 255.0f, BG_B / 255.0f, BG_A / 255.0f);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);
    bump_units_begin(1, CUBE_NORM_RGB8, &paletted);
    for (c = 0; c < 16; c++)
        for (k = 0; k < 4; k++)
            cell_light(c, Lk[c][k]);
    cells_draw(Lk);
    bump_units_end();
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    gp_extra(",\"cube\":\"rgb8_from_rgba\"");
    if (!bump_grab(paletted, 1))
        return;
    for (c = 0; c < 16; c++)
        bump_check_cell(c, "DOOM 3's flat normal map (unpaletted), constant light: alpha = "
                        "DOT3(128 128 255, L)", want_flat);
    gp_show();
}

/* one point light over a grid: L(x, y) = P - (x, y, 0), unnormalised, affine
 * in the position - exact under any triangulation */
static const double PL[3] = { 150.0, 110.0, 70.0 };

static void point_light(double x, double y, double L[3])
{
    L[0] = PL[0] - x;
    L[1] = PL[1] - y;
    L[2] = PL[2];
}

/* the whole 224 x 224 grid in ONE draw: 4 x 4 quads of 56 px, the 8 x 8
 * normal map on every quad (7 px a texel), the light vector per vertex */
static void varying_draw(void)
{
    int qx, qy;
    double L[3];
    glBegin(GL_QUADS);
    for (qy = 0; qy < 4; qy++)
        for (qx = 0; qx < 4; qx++) {
            double x0 = 16 + 56 * qx, y0 = 16 + 56 * qy, x1 = x0 + 56, y1 = y0 + 56;
            point_light(x0, y0, L);
            bump_vertex(x0, y0, 0, 0, L);
            point_light(x1, y0, L);
            bump_vertex(x1, y0, 1, 0, L);
            point_light(x1, y1, L);
            bump_vertex(x1, y1, 1, 1, L);
            point_light(x0, y1, L);
            bump_vertex(x0, y1, 0, 1, L);
        }
    glEnd();
}

void gpt_dot3_tex2_varying(void)
{
    int paletted, qx, qy, i, j, x, y, a;
    double L[3];
    if (!dot3_need() || !cube_ok() || !gp_need_units(2) ||
        !gp_need_fn((const void *)gpgl.p_glMultiTexCoord3fARB, "glMultiTexCoord3fARB") ||
        !gp_need_bits("destination alpha", gp.abits, 1))
        return;
    make_normals();
    gp_tol(3, DOT3_APPROX);
    gp_frame(BG_R / 255.0f, BG_G / 255.0f, BG_B / 255.0f, BG_A / 255.0f);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);
    bump_units_begin(0, CUBE_NORM_RGBA8, &paletted);
    varying_draw();
    bump_units_end();
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    gp_grab();
    gp_extra(",\"unit0\":\"%s\"", paletted ? "paletted_shared" : "rgba8");
    if (gp_region_is(16, 16, 240, 240, BG_R, BG_G, BG_B, BG_A, 0)) {
        gp_not_drawn("the bump pass left destination alpha untouched - the ICD dropped the draw");
        gp_show();
        return;
    }
    for (qy = 0; qy < 4; qy++)
        for (qx = 0; qx < 4; qx++)
            for (j = 0; j < NM; j++)
                for (i = 0; i < NM; i++) {
                    int xa = 16 + 56 * qx + 7 * i, ya = 16 + 56 * qy + 7 * j;
                    for (y = ya + 2; y < ya + 5; y++)
                        for (x = xa + 2; x < xa + 5; x++) {
                            point_light(x + 0.5, y + 0.5, L);
                            a = bump_expect(j * NM + i, L);
                            if (a < 0)
                                continue;
                            gp_check_rgba("DOT3_RGBA with a per-vertex light vector (informational): "
                                          "GL's dot at the interpolated vector", x, y, BG_R, BG_G,
                                          BG_B, a);
                        }
                }
    gp_show();
}

/* ---- DOOM 3's whole ARB interaction (draw_arb.cpp RB_ARB_DrawInteraction) -------------------------
 *   A  falloff -> alpha: colour masked, texgen S = the light's falloff plane,
 *      T = 0.5 and Q = 1 by planes (DOOM 3's NO_MIXED_TEXGEN), MODULATE white;
 *   B  the bump map -> alpha: blend DST_ALPHA/ZERO, colour masked, unit 0 the
 *      normal map, unit 1 DOT3_RGBA(normalization cube, PREVIOUS);
 *   C  diffuse x light projection x DST_ALPHA: blend DST_ALPHA/ONE, alpha
 *      masked, unit 0 the diffuse map (MODULATE x the diffuse colour), unit 1
 *      the light image by projective texgen S, T, Q.
 * The CPU does the same three passes with 8-bit storage between them. */
#define FALL_N 16
static unsigned char g_fall[FALL_N];        /* the falloff texture's alphas */
static unsigned char g_diff[NM * NM][3];    /* the diffuse map */
static unsigned char g_proj[4 * 4][3];      /* the light image */
static const GLfloat FALL_S[4] = { 1.0f / 256.0f, 0, 0, 0 }, FALL_T[4] = { 0, 0, 0, 0.5f },
                     FALL_Q[4] = { 0, 0, 0, 1.0f };
static const GLfloat PROJ_S[4] = { 0.0036f, 0.0004f, 0, 0.02f }, PROJ_T[4] = { -0.0003f, 0.0035f, 0, 0.05f },
                     PROJ_Q[4] = { 0.0004f, 0.0002f, 0, 0.92f };
static const unsigned char DIFFUSE_COLOR[4] = { 0xff, 0xe0, 0xc0, 0xff };

static void make_interaction_images(void)
{
    int k;
    for (k = 0; k < FALL_N; k++)
        g_fall[k] = (unsigned char)(255 - k * 15);
    for (k = 0; k < NM * NM; k++) {
        g_diff[k][0] = (unsigned char)(80 + (k * 37) % 170);
        g_diff[k][1] = (unsigned char)(60 + (k * 53) % 190);
        g_diff[k][2] = (unsigned char)(40 + (k * 29) % 200);
    }
    for (k = 0; k < 16; k++) {
        g_proj[k][0] = (unsigned char)(255 - (k * 11) % 90);
        g_proj[k][1] = (unsigned char)(200 + (k * 7) % 55);
        g_proj[k][2] = (unsigned char)(150 + (k * 13) % 105);
    }
}

/* the falloff texel along x (texgen s = x/256, 16 texels): -1 near a boundary */
static int falloff_at(double x)
{
    double u = x / 256.0 * FALL_N, fr = u - floor(u);
    if (fr < 0.05 || fr > 0.95)
        return -1;
    return g_fall[(int)floor(u) < 0 ? 0 : (int)floor(u) >= FALL_N ? FALL_N - 1 : (int)floor(u)];
}

/* the light image's texel at a pixel (projective texgen, NEAREST, clamped): -1 near a boundary */
static int proj_at(double x, double y)
{
    double p[3] = { x, y, 0.5 }, s, t, q, edge;
    double ps[4], pt[4], pq[4];
    int k, i, j;
    for (k = 0; k < 4; k++) {
        ps[k] = PROJ_S[k];
        pt[k] = PROJ_T[k];
        pq[k] = PROJ_Q[k];
    }
    q = gpm_plane(pq, p[0], p[1], p[2]);
    s = gpm_plane(ps, p[0], p[1], p[2]) / q;
    t = gpm_plane(pt, p[0], p[1], p[2]) / q;
    if (s <= 0.0 || s >= 1.0 || t <= 0.0 || t >= 1.0)
        return -1;
    gpm_nearest(s, t, 4, &i, &j, &edge);
    if (edge < 0.05)
        return -1;
    return j * 4 + i;
}

static void interaction_textures(GLuint *fall, GLuint *diff, GLuint *proj)
{
    unsigned char f[FALL_N * 2 * 4], d[NM * NM * 4], pj[16 * 4];
    int k;
    for (k = 0; k < FALL_N * 2; k++) {
        f[k * 4 + 0] = f[k * 4 + 1] = f[k * 4 + 2] = 255;
        f[k * 4 + 3] = g_fall[k % FALL_N];
    }
    for (k = 0; k < NM * NM; k++) {
        memcpy(d + k * 4, g_diff[k], 3);
        d[k * 4 + 3] = 255;
    }
    for (k = 0; k < 16; k++) {
        memcpy(pj + k * 4, g_proj[k], 3);
        pj[k * 4 + 3] = 255;
    }
    *fall = gp_tex2d(FALL_N, 2, f, GL_NEAREST, GL_NEAREST, gp_clamp());
    *diff = gp_tex2d(NM, NM, d, GL_NEAREST, GL_NEAREST, gp_clamp());
    *proj = gp_tex2d(4, 4, pj, GL_NEAREST, GL_NEAREST, gp_clamp());
}

/* passes A and C of the varying interaction: the whole grid in ONE draw, unit
 * 0's coordinates only (unit 1 is texgen) - pass B is varying_draw */
static void varying_grid(void)
{
    int qx, qy;
    glBegin(GL_QUADS);
    for (qy = 0; qy < 4; qy++)
        for (qx = 0; qx < 4; qx++) {
            double x0 = 16 + 56 * qx, y0 = 16 + 56 * qy;
            glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 0, 0);
            glVertex3f((GLfloat)x0, (GLfloat)y0, 0.5f);
            glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 1, 0);
            glVertex3f((GLfloat)(x0 + 56), (GLfloat)y0, 0.5f);
            glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 1, 1);
            glVertex3f((GLfloat)(x0 + 56), (GLfloat)(y0 + 56), 0.5f);
            glMultiTexCoord2fARB(GL_TEXTURE0_ARB, 0, 1);
            glVertex3f((GLfloat)x0, (GLfloat)(y0 + 56), 0.5f);
        }
    glEnd();
}

/* the geometry of one pass: 16 cells, ONE draw each as DOOM 3 draws a surface
 * (cells_draw; pass B with the cell's constant light on unit 1, A and C with
 * no unit-1 array - texgen), or the varying grid (one draw); unit 0
 * coordinates = the normal/diffuse map's */
static void interaction_geometry(int varying, int pass)
{
    double Lk[16][4][3];
    int c, k;
    if (varying) {
        if (pass == 1)
            varying_draw();
        else
            varying_grid();
        return;
    }
    for (c = 0; c < 16; c++)
        for (k = 0; k < 4; k++)
            cell_light(c, Lk[c][k]);
    cells_draw(pass == 1 ? Lk : NULL);
}

/* the expected alphas after A and B and colour after C at pixel (x, y) of
 * normal-map texel n under light L: 0 = not checkable here (a boundary) */
static int interaction_expect(double x, double y, int n, const double L[3], int *a1, int *a2,
                              int rgb[3])
{
    int f = falloff_at(x + 0.5), pj = proj_at(x + 0.5, y + 0.5), d, k;
    static const int bg[3] = { BG_R, BG_G, BG_B };
    if (f < 0 || pj < 0)
        return 0;
    d = bump_expect(n, L);
    if (d < 0)
        return 0;
    *a1 = f;
    *a2 = gpm_u8(d / 255.0 * f / 255.0);
    for (k = 0; k < 3; k++) {
        double add = g_diff[n][k] / 255.0 * DIFFUSE_COLOR[k] / 255.0 * g_proj[pj][k] / 255.0 *
                     *a2 / 255.0;
        rgb[k] = gpm_u8(bg[k] / 255.0 + add);
    }
    return 1;
}

static void interaction_run(int varying)
{
    GLuint fall, diff, proj;
    int paletted, i, j, x, y, a1, a2, rgb[3], qx, qy, c;
    unsigned crc_a;
    double L[3];
    if (!bump_need())
        return;
    make_normals();
    make_interaction_images();
    gp_tol(varying ? 4 : DOT3_TOL + 1, varying ? DOT3_APPROX : DOT3_APPROX + 6);
    gp_frame(BG_R / 255.0f, BG_G / 255.0f, BG_B / 255.0f, 0.0f);
    interaction_textures(&fall, &diff, &proj);

    /* A: falloff -> alpha */
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_TRUE);
    glColor4f(1, 1, 1, 1);
    glActiveTextureARB(GL_TEXTURE0_ARB);
    glEnable(GL_TEXTURE_2D);
    glBindTexture(GL_TEXTURE_2D, fall);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGeni(GL_Q, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGenfv(GL_S, GL_OBJECT_PLANE, FALL_S);
    glTexGenfv(GL_T, GL_OBJECT_PLANE, FALL_T);
    glTexGenfv(GL_Q, GL_OBJECT_PLANE, FALL_Q);
    glEnable(GL_TEXTURE_GEN_S);
    glEnable(GL_TEXTURE_GEN_T);
    glEnable(GL_TEXTURE_GEN_Q);
    interaction_geometry(varying, 0);
    glDisable(GL_TEXTURE_GEN_S);
    glDisable(GL_TEXTURE_GEN_T);
    glDisable(GL_TEXTURE_GEN_Q);
    glDisable(GL_TEXTURE_2D);
    gp_label("A-falloff");
    gp_grab();
    crc_a = gp_last_crc();
    for (c = 0; c < 16; c++) {
        int xa = varying ? 16 + 56 * (c & 3) : 8 + 62 * (c & 3);
        int ya = varying ? 16 + 56 * (c >> 2) : 8 + 62 * (c >> 2);
        for (y = ya + 1; y < ya + 55; y += 3)
            for (x = xa + 1; x < xa + 55; x += 3) {
                int f = falloff_at(x + 0.5);
                if (f >= 0)
                    gp_check_rgba("pass A: falloff -> alpha (colour masked)", x, y, BG_R, BG_G, BG_B, f);
            }
    }

    /* B: the bump map -> alpha, times the falloff in the destination */
    glEnable(GL_BLEND);
    glBlendFunc(GL_DST_ALPHA, GL_ZERO);
    bump_units_begin(0, CUBE_NORM_RGB8, &paletted);     /* the cube as DOOM 3 uploads it */
    interaction_geometry(varying, 1);
    bump_units_end();
    gp_label("B-bump");
    gp_grab();
    if (gp_last_crc() == crc_a) {
        gp_not_drawn("pass B (the DOT3 bump pass) left destination alpha exactly as pass A did - "
                     "the ICD dropped the DOT3 draws");
        glDisable(GL_BLEND);
        glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
        gp_show();
        return;
    }

    /* C: diffuse x light projection x DST_ALPHA, added */
    glBlendFunc(GL_DST_ALPHA, GL_ONE);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_FALSE);
    glColor4ub(DIFFUSE_COLOR[0], DIFFUSE_COLOR[1], DIFFUSE_COLOR[2], DIFFUSE_COLOR[3]);
    glActiveTextureARB(GL_TEXTURE0_ARB);
    glEnable(GL_TEXTURE_2D);
    glBindTexture(GL_TEXTURE_2D, diff);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    glActiveTextureARB(GL_TEXTURE1_ARB);
    glEnable(GL_TEXTURE_2D);
    glBindTexture(GL_TEXTURE_2D, proj);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE);
    glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGeni(GL_Q, GL_TEXTURE_GEN_MODE, GL_OBJECT_LINEAR);
    glTexGenfv(GL_S, GL_OBJECT_PLANE, PROJ_S);
    glTexGenfv(GL_T, GL_OBJECT_PLANE, PROJ_T);
    glTexGenfv(GL_Q, GL_OBJECT_PLANE, PROJ_Q);
    glEnable(GL_TEXTURE_GEN_S);
    glEnable(GL_TEXTURE_GEN_T);
    glEnable(GL_TEXTURE_GEN_Q);
    glActiveTextureARB(GL_TEXTURE0_ARB);
    interaction_geometry(varying, 2);
    glActiveTextureARB(GL_TEXTURE1_ARB);
    glDisable(GL_TEXTURE_GEN_S);
    glDisable(GL_TEXTURE_GEN_T);
    glDisable(GL_TEXTURE_GEN_Q);
    glDisable(GL_TEXTURE_2D);
    glActiveTextureARB(GL_TEXTURE0_ARB);
    glDisable(GL_TEXTURE_2D);
    glDisable(GL_BLEND);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    gp_label("C-diffuse");
    gp_grab();
    gp_extra(",\"unit0\":\"%s\"", paletted ? "paletted_shared" : "rgba8");
    /* pass C's picture: colour from all three passes, alpha from A x B */
    for (qy = 0; qy < 4; qy++)
        for (qx = 0; qx < 4; qx++) {
            c = qy * 4 + qx;
            for (j = 0; j < NM; j++)
                for (i = 0; i < NM; i++) {
                    int xa = (varying ? 16 + 56 * qx : 8 + 62 * qx) + 7 * i;
                    int ya = (varying ? 16 + 56 * qy : 8 + 62 * qy) + 7 * j;
                    for (y = ya + 2; y < ya + 5; y++)
                        for (x = xa + 2; x < xa + 5; x++) {
                            if (varying)
                                point_light(x + 0.5, y + 0.5, L);
                            else
                                cell_light(c, L);
                            if (!interaction_expect(x, y, j * NM + i, L, &a1, &a2, rgb))
                                continue;
                            gp_check_rgba(varying ? "the interaction, per-vertex light "
                                                    "(informational): colour, and alpha = falloff x dot" :
                                          "the interaction, constant light: colour = bg + diffuse x "
                                          "projection x (falloff x dot), alpha = falloff x dot",
                                          x, y, rgb[0], rgb[1], rgb[2], a2);
                        }
                }
        }
    gp_show();
}

void gpt_dot3_doom3(void)
{
    interaction_run(0);
}

void gpt_dot3_doom3_varying(void)
{
    interaction_run(1);
}
