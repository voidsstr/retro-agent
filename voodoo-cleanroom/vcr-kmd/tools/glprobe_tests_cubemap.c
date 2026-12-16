/*
 * glprobe_tests_cubemap.c - ARB_texture_cube_map (EXT_texture_cube_map, GL 1.3).
 *
 * Every expected texel comes from the selection table of the ARB_texture_cube_map
 * specification (core in OpenGL 1.3; "Cube Map Texture Selection", section
 * 3.8.6 of the OpenGL 2.0 specification) - glprobe_math.h gpm_cube_face:
 * the face is the coordinate of largest magnitude, s = (sc/|ma| + 1)/2,
 * t = (tc/|ma| + 1)/2 - and from the NEAREST / LINEAR rules of the GL 1.2
 * specification's section 3.8.5 (gpm_nearest, gpm_bilinear).
 *
 * The directions: each probe cell is drawn as two explicit triangles whose
 * vertex texture coordinates (or normals) are an AFFINE function of the
 * vertex position, d(x, y) = A + B (x - x0) + C (y - y0). GL interpolates
 * them linearly (w = 1, q = 1), so the direction at a pixel is d at its centre,
 * whichever diagonal a rasteriser splits on. Samples within a margin of a face
 * boundary (where |ma| and the next largest magnitude nearly tie - the choice
 * is the implementation's) or of a texel boundary are not checked.
 *
 * Our ICD (0.1.93) advertises cube maps only under RETROGL_EMULATE, and then
 * DROPS every draw that samples one except DOOM 3's DOT3 lookup
 * (RETROGL_CUBEMAP=skip): every test here then finds its cells untouched and
 * says NOT_DRAWN - distinctly, never a pass.
 */
#include "glprobe.h"

#define BG_R 0x14
#define BG_G 0x28
#define BG_B 0x3c

/* the six faces' solid colours (+X -X +Y -Y +Z -Z): none near the background */
static const unsigned char FACE_RGB[6][3] = { { 230, 30, 30 }, { 30, 200, 30 }, { 40, 40, 220 },
                                              { 220, 220, 40 }, { 200, 40, 200 }, { 40, 200, 200 } };

static int cube_need(void)
{
    if (gp_has("GL_ARB_texture_cube_map") || gp_has("GL_EXT_texture_cube_map"))
        return 1;
    return gp_need_core(1, 3, "GL_ARB_texture_cube_map");
}

/* a size x size cube map, every face filled by fill(face, i, j, rgba) */
static GLuint make_cube(int size, void (*fill)(int, int, int, int, unsigned char *), GLenum filt)
{
    static unsigned char px[64 * 64 * 4];
    GLuint t = 0;
    int f, i, j;
    glGenTextures(1, &t);
    gp_track_tex(t);
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARB, t);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_MIN_FILTER, (GLint)filt);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_MAG_FILTER, (GLint)filt);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_WRAP_S, (GLint)gp_clamp());
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARB, GL_TEXTURE_WRAP_T, (GLint)gp_clamp());
    for (f = 0; f < 6; f++) {
        for (j = 0; j < size; j++)
            for (i = 0; i < size; i++)
                fill(f, size, i, j, px + (j * size + i) * 4);
        glTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB + f, 0, GL_RGBA8, size, size, 0, GL_RGBA,
                     GL_UNSIGNED_BYTE, px);
    }
    return t;
}

static void fill_solid(int f, int size, int i, int j, unsigned char *p)
{
    (void)size; (void)i; (void)j;
    p[0] = FACE_RGB[f][0];
    p[1] = FACE_RGB[f][1];
    p[2] = FACE_RGB[f][2];
    p[3] = 255;
}

/* every texel of every face different: (i, j) in red/green, the face in blue */
static void fill_gradient(int f, int size, int i, int j, unsigned char *p)
{
    p[0] = (unsigned char)(i * (256 / size) + (128 / size));
    p[1] = (unsigned char)(j * (256 / size) + (128 / size));
    p[2] = (unsigned char)(30 + 40 * f);
    p[3] = 255;
}

static void gradient_texel(int f, int size, int i, int j, int rgb[3])
{
    unsigned char p[4];
    fill_gradient(f, size, i, j, p);
    rgb[0] = p[0];
    rgb[1] = p[1];
    rgb[2] = p[2];
}

/* DOOM 3's normalization cube: each texel the unit vector through its centre,
 * n * 0.5 + 0.5 (idImage::MakeNormalizeVectorCubeMap) */
static void fill_normalize(int f, int size, int i, int j, unsigned char *p)
{
    gpm_normcube_texel(f, size, i, j, p);
    p[3] = 255;
}

/* ---- probe cells: an affine direction field over a rectangle ----------------------------- */
typedef struct {
    int x0, y0, w, h;
    double A[3], B[3], C[3];    /* d = A + B (x - x0) + C (y - y0), x/y in pixels */
} probe;

static void field_at(const probe *p, double x, double y, double d[3])
{
    int k;
    for (k = 0; k < 3; k++)
        d[k] = p->A[k] + p->B[k] * (x - p->x0) + p->C[k] * (y - p->y0);
}

/* the field over a rectangle from four corner directions that are affine:
 * d(x0,y0) = c00, d(x1,y0) = c10, d(x0,y1) = c01 (the fourth follows) */
static probe probe_corners(int x0, int y0, int w, int h, const double c00[3], const double c10[3],
                           const double c01[3])
{
    probe p;
    int k;
    p.x0 = x0;
    p.y0 = y0;
    p.w = w;
    p.h = h;
    for (k = 0; k < 3; k++) {
        p.A[k] = c00[k];
        p.B[k] = (c10[k] - c00[k]) / w;
        p.C[k] = (c01[k] - c00[k]) / h;
    }
    return p;
}

/* emit one corner: the direction as texcoord (mode 0) or as the normal (mode 1) */
static void corner(const probe *p, int mode, double x, double y)
{
    double d[3];
    field_at(p, x, y, d);
    if (mode)
        glNormal3f((GLfloat)d[0], (GLfloat)d[1], (GLfloat)d[2]);
    else
        glTexCoord3f((GLfloat)d[0], (GLfloat)d[1], (GLfloat)d[2]);
    glVertex3f((GLfloat)x, (GLfloat)y, 0.5f);
}

static void draw_probe(const probe *p, int mode)
{
    double x0 = p->x0, y0 = p->y0, x1 = p->x0 + p->w, y1 = p->y0 + p->h;
    glBegin(GL_TRIANGLES);
    corner(p, mode, x0, y0);
    corner(p, mode, x1, y0);
    corner(p, mode, x1, y1);
    corner(p, mode, x0, y0);
    corner(p, mode, x1, y1);
    corner(p, mode, x0, y1);
    glEnd();
}

/* 1 when every probe cell is the background: the draws were dropped */
static int all_background(const probe *p, int n)
{
    int k;
    for (k = 0; k < n; k++)
        if (!gp_region_is(p[k].x0, p[k].y0, p[k].x0 + p[k].w, p[k].y0 + p[k].h, BG_R, BG_G, BG_B, -1,
                          2))
            return 0;
    return 1;
}

static void cube_frame(void)
{
    gp_frame(BG_R / 255.0f, BG_G / 255.0f, BG_B / 255.0f, 1.0f);
}

/* the direction (with ma = 1) through face f at (sc, tc) - gpm_cube_dir's
 * inverse table for any (sc, tc), not only texel centres */
static void face_dir(int f, double sc, double tc, double d[3])
{
    switch (f) {
    case 0:  d[0] = 1.0;  d[1] = -tc; d[2] = -sc; break;
    case 1:  d[0] = -1.0; d[1] = -tc; d[2] = sc;  break;
    case 2:  d[0] = sc;   d[1] = 1.0; d[2] = tc;  break;
    case 3:  d[0] = sc;   d[1] = -1.0; d[2] = -tc; break;
    case 4:  d[0] = sc;   d[1] = -tc; d[2] = 1.0; break;
    default: d[0] = -sc;  d[1] = -tc; d[2] = -1.0; break;
    }
}

/* a cell sweeping face f over sc in [s0,s1], tc in [t0,t1], scaled by k */
static probe face_sweep(int x0, int y0, int w, int h, int f, double s0, double s1, double t0,
                        double t1, double k)
{
    double c00[3], c10[3], c01[3];
    int i;
    face_dir(f, s0, t0, c00);
    face_dir(f, s1, t0, c10);
    face_dir(f, s0, t1, c01);
    for (i = 0; i < 3; i++) {
        c00[i] *= k;
        c10[i] *= k;
        c01[i] *= k;
    }
    return probe_corners(x0, y0, w, h, c00, c10, c01);
}

/* ---- cube_faces ------------------------------------------------------------------------ */
void gpt_cube_faces(void)
{
    probe p[18];
    int n = 0, f, k, x, y, face;
    double d[3], s, t, margin;
    if (!cube_need())
        return;
    /* row 1: each face's centre, a +-0.5 sweep (margin 0.5) */
    for (f = 0; f < 6; f++)
        p[n++] = face_sweep(4 + 42 * f, 208, 36, 40, f, -0.5, 0.5, -0.5, 0.5, 1.0 + 0.5 * f);
    /* row 2: each face toward an edge - sc from 0.70 to 0.97 (margin 0.03) */
    for (f = 0; f < 6; f++)
        p[n++] = face_sweep(4 + 42 * f, 152, 36, 48, f, 0.70, 0.97, (f & 1) ? -0.97 : 0.5,
                            (f & 1) ? -0.5 : 0.97, 2.0);
    /* row 3: across a face boundary - the major axis changes inside the cell */
    {
        static const double a[6][3][3] = {
            { { 1, 0.5, 0.2 }, { 1, 1.6, 0.2 }, { 1, 0.5, -0.3 } },      /* +X -> +Y */
            { { 0.3, -0.2, 1 }, { -1.5, -0.2, 1 }, { 0.3, 0.3, 1 } },    /* +Z -> -X */
            { { 0.1, -1, -0.4 }, { 0.1, -1, -1.7 }, { -0.3, -1, -0.4 } }, /* -Y -> -Z */
            { { 0.2, 1, -0.5 }, { 0.2, 0.4, -0.5 }, { 0.2, 1, -1.6 } },   /* +Y -> -Z */
            { { -1, 0.2, -0.3 }, { -1, -1.6, -0.3 }, { -1, 0.2, 0.4 } },  /* -X -> -Y */
            { { 0.5, 0.3, -1 }, { 1.7, 0.3, -1 }, { 0.5, -0.4, -1 } } };  /* -Z -> +X */
        for (k = 0; k < 6; k++)
            p[n++] = probe_corners(4 + 42 * k, 8, 36, 136, a[k][0], a[k][1], a[k][2]);
    }
    gp_tol(2, 2);
    cube_frame();
    glEnable(GL_TEXTURE_CUBE_MAP_ARB);
    make_cube(16, fill_solid, GL_NEAREST);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    for (k = 0; k < n; k++)
        draw_probe(&p[k], 0);
    glDisable(GL_TEXTURE_CUBE_MAP_ARB);
    gp_grab();
    if (all_background(p, n)) {
        gp_not_drawn("every cube-mapped cell is the background - the ICD dropped the draws "
                     "(our ICD: RETROGL_CUBEMAP=skip draws no cube map but DOOM 3's DOT3 lookup)");
        gp_show();
        return;
    }
    for (k = 0; k < n; k++)
        for (y = p[k].y0; y < p[k].y0 + p[k].h; y++)
            for (x = p[k].x0; x < p[k].x0 + p[k].w; x++) {
                field_at(&p[k], x + 0.5, y + 0.5, d);
                face = gpm_cube_face(d[0], d[1], d[2], &s, &t, &margin);
                if (margin < 0.01)
                    continue;           /* a near tie: the implementation's choice */
                gp_check_rgb(k < 6 ? "face centre: that face's colour" : k < 12 ?
                             "near a face edge (margin >= 0.03): still that face" :
                             "across a face boundary: the major axis picks the face",
                             x, y, FACE_RGB[face][0], FACE_RGB[face][1], FACE_RGB[face][2]);
            }
    gp_show();
}

/* ---- cube_gradient ------------------------------------------------------------------------ */
/* each face swept over sc, tc in [-0.9, 0.9]: every texel's (s, t) and face */
static int check_cell_texels(const probe *p, int size, int (*want)(const double d[3], int rgb[3]),
                             const char *what)
{
    int x, y, rgb[3], n = 0;
    double d[3];
    for (y = p->y0; y < p->y0 + p->h; y++)
        for (x = p->x0; x < p->x0 + p->w; x++) {
            field_at(p, x + 0.5, y + 0.5, d);
            if (!want(d, rgb))
                continue;
            gp_check_rgb(what, x, y, rgb[0], rgb[1], rgb[2]);
            n++;
        }
    (void)size;
    return n;
}

static int g_size;

/* the NEAREST texel of the gradient cube along d; 0 = too near a boundary */
static int want_gradient(const double d[3], int rgb[3])
{
    double s, t, margin, edge;
    int f, i, j;
    f = gpm_cube_face(d[0], d[1], d[2], &s, &t, &margin);
    if (margin < 0.01)
        return 0;
    gpm_nearest(s, t, g_size, &i, &j, &edge);
    if (edge < 0.15)
        return 0;
    gradient_texel(f, g_size, i, j, rgb);
    return 1;
}

static void sweep_six(probe *p)
{
    int f;
    for (f = 0; f < 6; f++)
        p[f] = face_sweep(2 + 85 * (f % 3), 128 - 120 * (f / 3) + 8, 84, 112, f, -0.9, 0.9, -0.9,
                          0.9, 1.0 + 0.25 * f);
}

void gpt_cube_gradient(void)
{
    probe p[6];
    int f;
    if (!cube_need())
        return;
    sweep_six(p);
    g_size = 16;
    gp_tol(2, 2);
    cube_frame();
    glEnable(GL_TEXTURE_CUBE_MAP_ARB);
    make_cube(16, fill_gradient, GL_NEAREST);
    gp_tex_quant(GL_TEXTURE_CUBE_MAP_POSITIVE_X_ARB);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    for (f = 0; f < 6; f++)
        draw_probe(&p[f], 0);
    glDisable(GL_TEXTURE_CUBE_MAP_ARB);
    gp_grab();
    if (all_background(p, 6)) {
        gp_not_drawn("every cube-mapped cell is the background - the ICD dropped the draws");
        gp_show();
        return;
    }
    for (f = 0; f < 6; f++)
        check_cell_texels(&p[f], 16, want_gradient,
                          "face swept over sc, tc in [-0.9, 0.9]: the texel at (s, t) of that face");
    gp_show();
}

/* ---- cube_normalize ------------------------------------------------------------------------ */
static int g_linear;
static double g_ang_max;

/* the normalization cube along d: NEAREST - the texel; LINEAR - the 2x2 blend
 * (CLAMP_TO_EDGE, a face on its own: samples within 1.5 texels of a face edge
 * are skipped, where a seamless implementation would differ) */
static int want_normalize(const double d[3], int rgb[3])
{
    static unsigned char face[32 * 32 * 3];
    static int face_built = -1;
    double s, t, margin, edge, o[3], n[3], dec[3], dot;
    int f, i, j, k;
    f = gpm_cube_face(d[0], d[1], d[2], &s, &t, &margin);
    if (margin < 0.01)
        return 0;
    if (!g_linear) {
        unsigned char tx[3];
        gpm_nearest(s, t, 32, &i, &j, &edge);
        if (edge < 0.15)
            return 0;
        gpm_normcube_texel(f, 32, i, j, tx);
        for (k = 0; k < 3; k++)
            rgb[k] = tx[k];
    } else {
        if (s * 32 < 1.5 || s * 32 > 30.5 || t * 32 < 1.5 || t * 32 > 30.5)
            return 0;
        if (face_built != f) {
            for (j = 0; j < 32; j++)
                for (i = 0; i < 32; i++)
                    gpm_normcube_texel(f, 32, i, j, face + (j * 32 + i) * 3);
            face_built = f;
        }
        gpm_bilinear(face, 32, 3, s, t, o);
        for (k = 0; k < 3; k++)
            rgb[k] = gpm_u8(o[k]);
    }
    /* how far the decoded vector is from normalize(d), in degrees (reported) */
    gpm_normalize(d, n);
    for (k = 0; k < 3; k++)
        dec[k] = rgb[k] / 255.0 * 2.0 - 1.0;
    gpm_normalize(dec, dec);
    dot = n[0] * dec[0] + n[1] * dec[1] + n[2] * dec[2];
    dot = dot > 1.0 ? 1.0 : dot;
    if (acos(dot) * 57.29577951 > g_ang_max)
        g_ang_max = acos(dot) * 57.29577951;
    return 1;
}

/* DOOM 3's light vectors: the light position minus the vertex, unnormalised -
 * affine in the vertex position, their length anything */
static void light_cells(probe *p)
{
    static const double L[6][3] = { { 40, 30, 90 }, { -300, 20, 50 }, { 60, 400, -80 },
                                    { 10, -250, 30 }, { -80, 60, -420 }, { 500, -40, 60 } };
    int k, i;
    for (k = 0; k < 6; k++) {
        double s = (k & 1) ? 0.6 : 1.7;     /* a different scale per cell: unnormalised */
        p[k].x0 = 2 + 85 * (k % 3);
        p[k].y0 = 136 - 128 * (k / 3);
        p[k].w = 84;
        p[k].h = 112;
        for (i = 0; i < 3; i++) {
            p[k].A[i] = s * (L[k][i] - (i == 0 ? p[k].x0 : i == 1 ? p[k].y0 : 0.0));
            p[k].B[i] = i == 0 ? -s : 0.0;
            p[k].C[i] = i == 1 ? -s : 0.0;
        }
    }
}

void gpt_cube_normalize(void)
{
    probe p[6];
    int pass, k, drawn = 0;
    if (!cube_need())
        return;
    light_cells(p);
    g_ang_max = 0.0;
    for (pass = 0; pass < 2 && gp_running(); pass++) {
        g_linear = pass;
        gp_tol(pass ? 2 : 1, pass ? 2 : 1);
        cube_frame();
        glEnable(GL_TEXTURE_CUBE_MAP_ARB);
        make_cube(32, fill_normalize, pass ? GL_LINEAR : GL_NEAREST);
        glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
        for (k = 0; k < 6; k++)
            draw_probe(&p[k], 0);
        glDisable(GL_TEXTURE_CUBE_MAP_ARB);
        gp_label(pass ? "linear" : "nearest");
        gp_grab();
        if (all_background(p, 6)) {
            gp_show();
            continue;
        }
        drawn++;
        for (k = 0; k < 6; k++)
            check_cell_texels(&p[k], 32, want_normalize, pass ?
                              "normalization cube, LINEAR, unnormalised light vector: the 2x2 blend" :
                              "normalization cube, NEAREST, unnormalised light vector: the texel");
        gp_show();
    }
    if (!drawn) {
        gp_not_drawn("every cube-mapped cell is the background, NEAREST and LINEAR - the ICD "
                     "dropped the draws");
        return;
    }
    gp_extra(",\"max_angle_deg\":%.2f", g_ang_max);
}

/* ---- texgen NORMAL_MAP ----------------------------------------------------------------------- */
void gpt_cube_texgen_normal(void)
{
    probe p[6];
    int f;
    if (!cube_need())
        return;
    sweep_six(p);
    g_size = 16;
    gp_tol(2, 2);
    cube_frame();
    glEnable(GL_TEXTURE_CUBE_MAP_ARB);
    make_cube(16, fill_gradient, GL_NEAREST);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_NORMAL_MAP_ARB);
    glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_NORMAL_MAP_ARB);
    glTexGeni(GL_R, GL_TEXTURE_GEN_MODE, GL_NORMAL_MAP_ARB);
    glEnable(GL_TEXTURE_GEN_S);
    glEnable(GL_TEXTURE_GEN_T);
    glEnable(GL_TEXTURE_GEN_R);
    /* the modelview is the identity: the eye-space normal is the normal given */
    for (f = 0; f < 6; f++)
        draw_probe(&p[f], 1);
    glDisable(GL_TEXTURE_GEN_S);
    glDisable(GL_TEXTURE_GEN_T);
    glDisable(GL_TEXTURE_GEN_R);
    glDisable(GL_TEXTURE_CUBE_MAP_ARB);
    gp_grab();
    if (all_background(p, 6)) {
        gp_not_drawn("every NORMAL_MAP texgen cell is the background - the ICD dropped the draws");
        gp_show();
        return;
    }
    for (f = 0; f < 6; f++)
        check_cell_texels(&p[f], 16, want_gradient,
                          "texgen NORMAL_MAP: the texel the interpolated normal selects");
    gp_show();
}

/* ---- texgen REFLECTION_MAP -------------------------------------------------------------------- */
/* explicit triangles: r = u - 2n(n.u) per VERTEX (u = the unit vector from the
 * eye-space origin to the vertex, the modelview being the identity; n unit),
 * interpolated linearly inside each triangle - r is not affine in the position,
 * so the check finds each pixel's own triangle and its barycentric weights */
typedef struct { double v[3][2]; double r[3][3]; } rtri;

static void reflect_at(double x, double y, const double n[3], double r[3])
{
    double e[3];
    e[0] = x;
    e[1] = y;
    e[2] = 0.5;
    gpm_reflect(e, n, r);
}

void gpt_cube_texgen_reflect(void)
{
    /* per cell (4 x 2 cells of 60 x 112 px, two triangles each): one unit normal
     * per corner, so each vertex reflects differently */
    static const double N[8][3] = { { 0, 0, 1 }, { 1, 0, 0.3 }, { -0.4, 1, 0.2 }, { 0.2, -1, 0.3 },
                                    { -1, -0.3, 0.4 }, { 0.6, 0.6, -1 }, { -0.7, 0.2, -0.9 },
                                    { 0.1, -0.5, 1 } };
    rtri tri[16];
    probe cellp[8];
    int nt = 0, c, k, q, x, y, ch, face, i, j;
    double w[3], r[3], s, t, margin, edge, n0[3], n1[3];
    if (!cube_need())
        return;
    for (c = 0; c < 8; c++) {
        double x0 = 4 + 63 * (c % 4), y0 = 136 - 128 * (c / 4), x1 = x0 + 60, y1 = y0 + 112;
        double cx[4] = { x0, x1, x1, x0 }, cy[4] = { y0, y0, y1, y1 }, rr[4][3];
        gpm_normalize(N[c], n0);
        gpm_normalize(N[(c + 3) % 8], n1);
        for (q = 0; q < 4; q++) {
            double nn[3], m[3];
            for (k = 0; k < 3; k++)
                m[k] = (q == 0 || q == 3) ? n0[k] : n1[k];
            gpm_normalize(m, nn);
            reflect_at(cx[q], cy[q], nn, rr[q]);
        }
        for (k = 0; k < 2; k++) {
            static const int idx[2][3] = { { 0, 1, 2 }, { 0, 2, 3 } };
            for (q = 0; q < 3; q++) {
                int vi = idx[k][q];
                tri[nt].v[q][0] = cx[vi];
                tri[nt].v[q][1] = cy[vi];
                memcpy(tri[nt].r[q], rr[vi], sizeof rr[vi]);
            }
            nt++;
        }
        cellp[c].x0 = (int)x0;
        cellp[c].y0 = (int)y0;
        cellp[c].w = 60;
        cellp[c].h = 112;
    }
    g_size = 16;
    gp_tol(2, 2);
    cube_frame();
    glEnable(GL_TEXTURE_CUBE_MAP_ARB);
    make_cube(16, fill_gradient, GL_NEAREST);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    glTexGeni(GL_S, GL_TEXTURE_GEN_MODE, GL_REFLECTION_MAP_ARB);
    glTexGeni(GL_T, GL_TEXTURE_GEN_MODE, GL_REFLECTION_MAP_ARB);
    glTexGeni(GL_R, GL_TEXTURE_GEN_MODE, GL_REFLECTION_MAP_ARB);
    glEnable(GL_TEXTURE_GEN_S);
    glEnable(GL_TEXTURE_GEN_T);
    glEnable(GL_TEXTURE_GEN_R);
    glBegin(GL_TRIANGLES);
    for (c = 0; c < 8; c++) {
        double x0 = 4 + 63 * (c % 4), y0 = 136 - 128 * (c / 4), x1 = x0 + 60, y1 = y0 + 112;
        double cx[4] = { x0, x1, x1, x0 }, cy[4] = { y0, y0, y1, y1 };
        static const int idx[6] = { 0, 1, 2, 0, 2, 3 };
        for (q = 0; q < 6; q++) {
            int vi = idx[q];
            double nn[3], m[3];
            gpm_normalize(N[c], n0);
            gpm_normalize(N[(c + 3) % 8], n1);
            for (k = 0; k < 3; k++)
                m[k] = (vi == 0 || vi == 3) ? n0[k] : n1[k];
            gpm_normalize(m, nn);
            glNormal3f((GLfloat)nn[0], (GLfloat)nn[1], (GLfloat)nn[2]);
            glVertex3f((GLfloat)cx[vi], (GLfloat)cy[vi], 0.5f);
        }
    }
    glEnd();
    glDisable(GL_TEXTURE_GEN_S);
    glDisable(GL_TEXTURE_GEN_T);
    glDisable(GL_TEXTURE_GEN_R);
    glDisable(GL_TEXTURE_CUBE_MAP_ARB);
    gp_grab();
    if (all_background(cellp, 8)) {
        gp_not_drawn("every REFLECTION_MAP texgen cell is the background - the ICD dropped the draws");
        gp_show();
        return;
    }
    for (k = 0; k < nt; k++) {
        int xa = (int)tri[k].v[0][0], ya = (int)tri[k].v[0][1];
        for (y = ya; y < ya + 112; y++)
            for (x = xa; x < xa + 60; x++) {
                int rgb[3];
                if (gpm_bary(tri[k].v, x + 0.5, y + 0.5, w) < 1.0)
                    continue;           /* not this triangle's, or too near its edge */
                for (ch = 0; ch < 3; ch++)
                    r[ch] = w[0] * tri[k].r[0][ch] + w[1] * tri[k].r[1][ch] + w[2] * tri[k].r[2][ch];
                face = gpm_cube_face(r[0], r[1], r[2], &s, &t, &margin);
                if (margin < 0.02)
                    continue;
                gpm_nearest(s, t, 16, &i, &j, &edge);
                if (edge < 0.2)
                    continue;
                gradient_texel(face, 16, i, j, rgb);
                gp_check_rgb("texgen REFLECTION_MAP: the texel r = u - 2n(n.u) selects", x, y,
                             rgb[0], rgb[1], rgb[2]);
            }
    }
    gp_show();
}
