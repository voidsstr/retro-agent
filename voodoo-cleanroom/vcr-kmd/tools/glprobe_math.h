/*
 * glprobe_math.h - the arithmetic every glprobe expected value comes from.
 *
 * No Win32 and no GL in here, on purpose: tests/python/test_glprobe.py
 * compiles this header for the dev host and checks each function against an
 * INDEPENDENT Python computation of the same rule (the DOT3 formula, the
 * cube map face table, the combine and texture-environment functions, the
 * blend equations, the S3TC and FXT1 decoders). An expected value is then not
 * only as right as the C that drew the scene, and the Wine run against a
 * full GL implementation (glprobe_wine.sh) checks the same numbers a third
 * way, on real rasterisation.
 *
 * Conventions: colour values are doubles in [0,1] unless a name says 8-bit;
 * 8-bit values are 0..255 with v/255 as their [0,1] value (OpenGL's unsigned
 * normalised conversion, GL 1.2 section 2.14.9 / table 2.9).
 */
#ifndef GLPROBE_MATH_H
#define GLPROBE_MATH_H

#include <math.h>
#include <stddef.h>
#include <string.h>

/* ---- 8-bit <-> [0,1] -------------------------------------------------------- */

static inline double gpm_f(int v) { return v / 255.0; }

static inline double gpm_clamp01(double f) { return f < 0.0 ? 0.0 : f > 1.0 ? 1.0 : f; }

/* [0,1] -> 0..255, clamped, rounded to nearest (NaN -> 0) */
static inline int gpm_u8(double f)
{
    if (!(f > 0.0))
        return 0;
    if (f >= 1.0)
        return 255;
    return (int)floor(f * 255.0 + 0.5);
}

/* The allowance a framebuffer or texture channel of `bits` bits adds to a
 * comparison made in 8-bit units: one step of that channel, rounded up
 * (5 bits: 9, 6 bits: 5, 4 bits: 17, 8 bits or more: 1, none: 0). A value
 * stored at that precision and expanded back can be off by up to one step,
 * depending on how the implementation rounds and replicates bits. */
static inline int gpm_quantum(int bits)
{
    if (bits <= 0)
        return 0;
    if (bits >= 8)
        return 1;
    return (255 + (1 << bits) - 2) / ((1 << bits) - 1);
}

/* ---- ARB_texture_env_dot3 ----------------------------------------------------
 * ARB_texture_env_dot3 (core in GL 1.3, the "Texture Environments and Texture
 * Functions" section): DOT3_RGB and DOT3_RGBA compute
 *     4 * ((a.r - 0.5)*(b.r - 0.5) + (a.g - 0.5)*(b.g - 0.5) + (a.b - 0.5)*(b.b - 0.5))
 * placed in R, G and B (and A for DOT3_RGBA), multiplied by RGB_SCALE (1, 2
 * or 4) like every COMBINE result, and clamped to [0,1]. (EXT_texture_env_dot3
 * is NOT this: it ignores the scale - glprobe uses the ARB tokens only.)
 * a, b: 8-bit RGB. */
static inline double gpm_dot3(const unsigned char a[3], const unsigned char b[3], int scale)
{
    double d = 0.0;
    int i;
    for (i = 0; i < 3; i++)
        d += (gpm_f(a[i]) - 0.5) * (gpm_f(b[i]) - 0.5);
    return gpm_clamp01(4.0 * d * scale);
}

/* a unit vector's 8-bit encoding n * 0.5 + 0.5 (the normal map / the
 * normalization cube map convention DOOM 3's ARB path relies on) */
static inline void gpm_encode_vec(const double n[3], unsigned char out[3])
{
    int i;
    for (i = 0; i < 3; i++)
        out[i] = (unsigned char)gpm_u8(n[i] * 0.5 + 0.5);
}

static inline void gpm_normalize(const double v[3], double out[3])
{
    double l = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    if (l <= 0.0) {
        out[0] = out[1] = 0.0;
        out[2] = 1.0;
        return;
    }
    out[0] = v[0] / l;
    out[1] = v[1] / l;
    out[2] = v[2] / l;
}

/* ---- ARB_texture_env_combine ------------------------------------------------
 * The COMBINE_RGB / COMBINE_ALPHA functions (ARB_texture_env_combine table;
 * GL 1.3 table 3.20), on arguments already passed through their operands,
 * then multiplied by RGB_SCALE / ALPHA_SCALE and clamped to [0,1]. */
enum { GPM_C_REPLACE, GPM_C_MODULATE, GPM_C_ADD, GPM_C_ADD_SIGNED, GPM_C_INTERPOLATE,
       GPM_C_SUBTRACT };

static inline double gpm_combine(int fn, double a0, double a1, double a2, double scale)
{
    double r;
    switch (fn) {
    case GPM_C_REPLACE:     r = a0; break;
    case GPM_C_MODULATE:    r = a0 * a1; break;
    case GPM_C_ADD:         r = a0 + a1; break;
    case GPM_C_ADD_SIGNED:  r = a0 + a1 - 0.5; break;
    case GPM_C_INTERPOLATE: r = a0 * a2 + a1 * (1.0 - a2); break;
    case GPM_C_SUBTRACT:    r = a0 - a1; break;
    default:                r = 0.0; break;
    }
    return gpm_clamp01(r * scale);
}

/* an operand: SRC_COLOR, ONE_MINUS_SRC_COLOR, SRC_ALPHA, ONE_MINUS_SRC_ALPHA
 * (ARB_texture_env_combine table 3.21/3.22): c = the source's channel,
 * a = its alpha */
enum { GPM_OP_COLOR, GPM_OP_ONE_MINUS_COLOR, GPM_OP_ALPHA, GPM_OP_ONE_MINUS_ALPHA };

static inline double gpm_operand(int op, double c, double a)
{
    switch (op) {
    case GPM_OP_ONE_MINUS_COLOR: return 1.0 - c;
    case GPM_OP_ALPHA:           return a;
    case GPM_OP_ONE_MINUS_ALPHA: return 1.0 - a;
    default:                     return c;
    }
}

/* ---- the fixed texture environment (GL 1.2 tables 3.18/3.19, GL 1.3's ADD) ---
 * f = the incoming fragment colour, t = the texel, c = TEXTURE_ENV_COLOR,
 * all RGBA in [0,1]; has_alpha = the texture's base format carries alpha
 * (RGBA; an RGB texture behaves as At = 1 and leaves the fragment's alpha). */
enum { GPM_ENV_REPLACE, GPM_ENV_MODULATE, GPM_ENV_DECAL, GPM_ENV_BLEND, GPM_ENV_ADD };

static inline void gpm_texenv(int env, int has_alpha, const double f[4], const double t[4],
                              const double c[4], double out[4])
{
    int i;
    double at = has_alpha ? t[3] : 1.0;
    for (i = 0; i < 3; i++) {
        switch (env) {
        case GPM_ENV_REPLACE:  out[i] = t[i]; break;
        case GPM_ENV_MODULATE: out[i] = f[i] * t[i]; break;
        case GPM_ENV_DECAL:    out[i] = f[i] * (1.0 - at) + t[i] * at; break;
        case GPM_ENV_BLEND:    out[i] = f[i] * (1.0 - t[i]) + c[i] * t[i]; break;
        case GPM_ENV_ADD:      out[i] = gpm_clamp01(f[i] + t[i]); break;
        default:               out[i] = f[i]; break;
        }
    }
    if (!has_alpha || env == GPM_ENV_DECAL)
        out[3] = f[3];
    else if (env == GPM_ENV_REPLACE)
        out[3] = t[3];
    else
        out[3] = f[3] * t[3];
}

/* ---- blending (GL 1.2 section 4.1.7, tables 4.1 and 4.2) -------------------
 * result = s * Sf + d * Df per channel, clamped. A framebuffer with no alpha
 * bitplanes reads its destination alpha as 1.0 - the caller passes d[3] = 1. */
enum { GPM_B_ZERO, GPM_B_ONE, GPM_B_SRC_COLOR, GPM_B_ONE_MINUS_SRC_COLOR, GPM_B_DST_COLOR,
       GPM_B_ONE_MINUS_DST_COLOR, GPM_B_SRC_ALPHA, GPM_B_ONE_MINUS_SRC_ALPHA, GPM_B_DST_ALPHA,
       GPM_B_ONE_MINUS_DST_ALPHA };

static inline double gpm_blend_factor(int f, int ch, const double s[4], const double d[4])
{
    switch (f) {
    case GPM_B_ZERO:                return 0.0;
    case GPM_B_ONE:                 return 1.0;
    case GPM_B_SRC_COLOR:           return s[ch];
    case GPM_B_ONE_MINUS_SRC_COLOR: return 1.0 - s[ch];
    case GPM_B_DST_COLOR:           return d[ch];
    case GPM_B_ONE_MINUS_DST_COLOR: return 1.0 - d[ch];
    case GPM_B_SRC_ALPHA:           return s[3];
    case GPM_B_ONE_MINUS_SRC_ALPHA: return 1.0 - s[3];
    case GPM_B_DST_ALPHA:           return d[3];
    case GPM_B_ONE_MINUS_DST_ALPHA: return 1.0 - d[3];
    default:                        return 0.0;
    }
}

static inline void gpm_blend(int sf, int df, const double s[4], const double d[4], double out[4])
{
    int ch;
    for (ch = 0; ch < 4; ch++)
        out[ch] = gpm_clamp01(s[ch] * gpm_blend_factor(sf, ch, s, d) +
                              d[ch] * gpm_blend_factor(df, ch, s, d));
}

/* ---- cube maps: the selection table of the ARB_texture_cube_map
 * specification (core in OpenGL 1.3; "Cube Map Texture Selection", section
 * 3.8.6 of the OpenGL 2.0 specification) -------------------------------------
 * The face is the one named by the coordinate of largest magnitude; then
 *     major axis   face   sc    tc    ma
 *        +rx        +X    -rz   -ry   rx
 *        -rx        -X    +rz   -ry   rx
 *        +ry        +Y    +rx   +rz   ry
 *        -ry        -Y    +rx   -rz   ry
 *        +rz        +Z    +rx   -ry   rz
 *        -rz        -Z    -rx   -ry   rz
 * and s = (sc/|ma| + 1)/2, t = (tc/|ma| + 1)/2. Faces are numbered in GL's
 * enum order (TEXTURE_CUBE_MAP_POSITIVE_X_ARB + n): 0 +X, 1 -X, 2 +Y, 3 -Y,
 * 4 +Z, 5 -Z. "If more than one coordinate has the largest magnitude" the
 * choice is the implementation's - *margin (|ma| minus the next largest
 * magnitude, over |ma|) lets a caller skip directions near such a tie. */
static inline int gpm_cube_face(double rx, double ry, double rz, double *s, double *t,
                                double *margin)
{
    double ax = fabs(rx), ay = fabs(ry), az = fabs(rz), sc, tc, ma, second;
    int f;
    if (ax >= ay && ax >= az) {
        f = rx >= 0.0 ? 0 : 1;
        ma = ax;
        second = ay > az ? ay : az;
        sc = rx >= 0.0 ? -rz : rz;
        tc = -ry;
    } else if (ay >= az) {
        f = ry >= 0.0 ? 2 : 3;
        ma = ay;
        second = ax > az ? ax : az;
        sc = rx;
        tc = ry >= 0.0 ? rz : -rz;
    } else {
        f = rz >= 0.0 ? 4 : 5;
        ma = az;
        second = ax > ay ? ax : ay;
        sc = rz >= 0.0 ? rx : -rx;
        tc = -ry;
    }
    if (ma <= 0.0) {
        *s = *t = 0.5;
        *margin = 0.0;
        return f;
    }
    *s = (sc / ma + 1.0) * 0.5;
    *t = (tc / ma + 1.0) * 0.5;
    *margin = (ma - second) / ma;
    return f;
}

/* the direction through the centre of texel (i, j) of face f of a size x size
 * cube map - the inverse of gpm_cube_face (ma = 1) */
static inline void gpm_cube_dir(int f, int size, int i, int j, double d[3])
{
    double sc = 2.0 * (i + 0.5) / size - 1.0, tc = 2.0 * (j + 0.5) / size - 1.0;
    switch (f) {
    case 0:  d[0] = 1.0;  d[1] = -tc; d[2] = -sc; break;
    case 1:  d[0] = -1.0; d[1] = -tc; d[2] = sc;  break;
    case 2:  d[0] = sc;   d[1] = 1.0; d[2] = tc;  break;
    case 3:  d[0] = sc;   d[1] = -1.0; d[2] = -tc; break;
    case 4:  d[0] = sc;   d[1] = -tc; d[2] = 1.0; break;
    default: d[0] = -sc;  d[1] = -tc; d[2] = -1.0; break;
    }
}

/* texel (i, j) of face f of a NORMALIZATION cube map: the unit vector
 * through its centre, encoded n * 0.5 + 0.5 (what DOOM 3 builds at start-up,
 * idImage::MakeNormalizeVectorCubeMap) */
static inline void gpm_normcube_texel(int f, int size, int i, int j, unsigned char out[3])
{
    double d[3], n[3];
    gpm_cube_dir(f, size, i, j, d);
    gpm_normalize(d, n);
    gpm_encode_vec(n, out);
}

/* (s, t) in [0,1] -> the NEAREST texel of a size x size image, the way GL
 * 1.2 section 3.8.5 picks it: i = floor(s * size), clamped to the edge. *edge =
 * the distance from the sample to the nearest texel boundary, in texels
 * (callers skip samples within a small margin of one). */
static inline void gpm_nearest(double s, double t, int size, int *i, int *j, double *edge)
{
    double u = s * size, v = t * size, fu, fv;
    *i = (int)floor(u);
    *j = (int)floor(v);
    fu = u - floor(u);
    fv = v - floor(v);
    fu = fu < 0.5 ? fu : 1.0 - fu;
    fv = fv < 0.5 ? fv : 1.0 - fv;
    *edge = fu < fv ? fu : fv;
    if (*i < 0) *i = 0;
    if (*i >= size) *i = size - 1;
    if (*j < 0) *j = 0;
    if (*j >= size) *j = size - 1;
}

/* GL_LINEAR at (s, t) of a size x size image with CLAMP_TO_EDGE (GL 1.2
 * section 3.8.6, the 2x2 footprint around u = s*size - 1/2); img is size*size
 * texels of `comps` bytes, row 0 first (t = 0). out[comps] in [0,1]. */
static inline void gpm_bilinear(const unsigned char *img, int size, int comps, double s, double t,
                                double *out)
{
    double u = s * size - 0.5, v = t * size - 0.5, a, b;
    int i0 = (int)floor(u), j0 = (int)floor(v), i1, j1, c;
    a = u - i0;
    b = v - j0;
    i1 = i0 + 1;
    j1 = j0 + 1;
    if (i0 < 0) i0 = 0;
    if (i1 < 0) i1 = 0;
    if (j0 < 0) j0 = 0;
    if (j1 < 0) j1 = 0;
    if (i0 >= size) i0 = size - 1;
    if (i1 >= size) i1 = size - 1;
    if (j0 >= size) j0 = size - 1;
    if (j1 >= size) j1 = size - 1;
    for (c = 0; c < comps; c++)
        out[c] = ((1 - a) * (1 - b) * img[(j0 * size + i0) * comps + c] +
                  a * (1 - b) * img[(j0 * size + i1) * comps + c] +
                  (1 - a) * b * img[(j1 * size + i0) * comps + c] +
                  a * b * img[(j1 * size + i1) * comps + c]) / 255.0;
}

/* ---- texgen (GL 1.2 section 2.10.4; ARB_texture_cube_map) -------------------- */

/* OBJECT_LINEAR: g = p1*xo + p2*yo + p3*zo + p4*wo */
static inline double gpm_plane(const double p[4], double x, double y, double z)
{
    return p[0] * x + p[1] * y + p[2] * z + p[3];
}

/* REFLECTION_MAP_ARB: r = u - 2 n (n . u), u = the unit vector from the eye
 * (the origin of eye space) to the vertex, n = the eye-space normal */
static inline void gpm_reflect(const double eye_pos[3], const double n[3], double r[3])
{
    double u[3], d;
    int i;
    gpm_normalize(eye_pos, u);
    d = n[0] * u[0] + n[1] * u[1] + n[2] * u[2];
    for (i = 0; i < 3; i++)
        r[i] = u[i] - 2.0 * n[i] * d;
}

/* ---- rasterisation -------------------------------------------------------------
 * Barycentric weights of the point (px, py) in the triangle v[3] (window
 * coordinates; a pixel's sample point is its centre, x + 1/2, y + 1/2).
 * Returns the smallest distance, in pixels, from the point to the triangle's
 * edges - negative outside - so a caller keeps away from edges where the
 * rasteriser's own sub-pixel snapping decides coverage. */
static inline double gpm_bary(const double v[3][2], double px, double py, double w[3])
{
    double area = (v[1][0] - v[0][0]) * (v[2][1] - v[0][1]) -
                  (v[2][0] - v[0][0]) * (v[1][1] - v[0][1]);
    double dmin = 1e30, d;
    int k;
    if (area == 0.0) {
        w[0] = w[1] = w[2] = 0.0;
        return -1e30;
    }
    w[0] = ((v[1][0] - px) * (v[2][1] - py) - (v[2][0] - px) * (v[1][1] - py)) / area;
    w[1] = ((v[2][0] - px) * (v[0][1] - py) - (v[0][0] - px) * (v[2][1] - py)) / area;
    w[2] = 1.0 - w[0] - w[1];
    for (k = 0; k < 3; k++) {
        /* distance to the edge opposite vertex k = w[k] * 2*area / |edge| */
        const double *a = v[(k + 1) % 3], *b = v[(k + 2) % 3];
        double len = sqrt((b[0] - a[0]) * (b[0] - a[0]) + (b[1] - a[1]) * (b[1] - a[1]));
        d = len > 0.0 ? w[k] * fabs(area) / len : -1e30;
        if (d < dmin)
            dmin = d;
    }
    return dmin;
}

/* ---- S3TC (EXT_texture_compression_s3tc) --------------------------------------
 * Texel (x, y) of one 4x4 block, as 0xAARRGGBB. fmt: 1 = DXT1 RGB, 2 = DXT1
 * RGBA, 3 = DXT3, 5 = DXT5. Colours: RGB565 endpoints expanded by bit
 * replication, the two interpolants (2c0 + c1)/3 and (c0 + 2c1)/3 - or, for
 * DXT1 with c0 <= c1, (c0 + c1)/2 and black (transparent in DXT1 RGBA) - in
 * 8-bit integer arithmetic, as Mesa's reference decoder and d3dprobe's do. */
static inline void gpm_565(unsigned v, int *r, int *g, int *b)
{
    *r = (int)(v >> 11) & 31;
    *g = (int)(v >> 5) & 63;
    *b = (int)v & 31;
    *r = *r << 3 | *r >> 2;
    *g = *g << 2 | *g >> 4;
    *b = *b << 3 | *b >> 2;
}

static inline unsigned gpm_dxt_texel(const unsigned char *blk, int fmt, int x, int y)
{
    const unsigned char *col = (fmt == 1 || fmt == 2) ? blk : blk + 8;
    unsigned c0 = col[0] | col[1] << 8, c1 = col[2] | col[3] << 8;
    unsigned bits = (unsigned)col[4] | (unsigned)col[5] << 8 | (unsigned)col[6] << 16 |
                    (unsigned)col[7] << 24;
    int r[4], g[4], b[4], a = 255, idx, i, n;
    gpm_565(c0, &r[0], &g[0], &b[0]);
    gpm_565(c1, &r[1], &g[1], &b[1]);
    if (fmt > 2 || c0 > c1) {
        r[2] = (2 * r[0] + r[1]) / 3; g[2] = (2 * g[0] + g[1]) / 3; b[2] = (2 * b[0] + b[1]) / 3;
        r[3] = (r[0] + 2 * r[1]) / 3; g[3] = (g[0] + 2 * g[1]) / 3; b[3] = (b[0] + 2 * b[1]) / 3;
    } else {
        r[2] = (r[0] + r[1]) / 2; g[2] = (g[0] + g[1]) / 2; b[2] = (b[0] + b[1]) / 2;
        r[3] = g[3] = b[3] = 0;
    }
    idx = (int)(bits >> (2 * (y * 4 + x))) & 3;
    if (fmt == 2 && c0 <= c1 && idx == 3)
        a = 0;
    if (fmt == 3) {
        n = (blk[(y * 4 + x) / 2] >> (((y * 4 + x) & 1) * 4)) & 15;
        a = n << 4 | n;
    } else if (fmt == 5) {
        int a0 = blk[0], a1 = blk[1], al[8];
        unsigned long long ab = 0;
        for (i = 0; i < 6; i++)
            ab |= (unsigned long long)blk[2 + i] << (8 * i);
        al[0] = a0;
        al[1] = a1;
        if (a0 > a1) {
            for (i = 1; i < 7; i++)
                al[i + 1] = ((7 - i) * a0 + i * a1) / 7;
        } else {
            for (i = 1; i < 5; i++)
                al[i + 1] = ((5 - i) * a0 + i * a1) / 5;
            al[6] = 0;
            al[7] = 255;
        }
        a = al[(int)((ab >> (3 * (y * 4 + x))) & 7)];
    }
    return (unsigned)a << 24 | (unsigned)r[idx] << 16 | (unsigned)g[idx] << 8 | (unsigned)b[idx];
}

/* ---- FXT1 (3DFX_texture_compression_FXT1) ---------------------------------------
 * One 128-bit block covers 8x4 texels: texel (x, y) is t = x + 4y in the left
 * 4x4 half and 16 + (x - 4) + 4y in the right. The mode is bits 125..127
 * (b125 + 2 b126 + 4 b127): 0/1 CC_HI, 2 CC_CHROMA, 3 CC_ALPHA, 4..7 CC_MIXED
 * (Mesa's fxt1_decode_1, written from 3dfx's own decoder). glprobe generates and
 * decodes the first two:
 *   CC_HI: 3-bit indices for the 32 texels in bits 0..95; colour 0 (RGB555,
 *     blue in the low bits) at bits 96..110, colour 1 at 111..125; index 0 =
 *     colour 0, 6 = colour 1, 1..5 = ((6-t) c0 + t c1 + 3) / 6 on the 8-bit
 *     expansions, 7 = transparent black;
 *   CC_CHROMA: 2-bit indices in bits 0..63, four RGB555 colours at bits
 *     64..123, no interpolation.
 * Channels expand from 5 bits as round(c * 255 / 31) (Mesa's _rgb_scale_5;
 * hardware replicates bits, at most 1 apart - inside every tolerance here).
 * Returns 0xAARRGGBB; 0 (alpha 0) for a mode not decoded here. */
static inline int gpm_up5(unsigned c) { return (int)(((c & 31) * 255 + 15) / 31); }

static inline unsigned gpm_fxt1_bits(const unsigned char *blk, int at, int n)
{
    unsigned v = 0;
    int k;
    for (k = 0; k < n; k++)
        v |= (unsigned)((blk[(at + k) >> 3] >> ((at + k) & 7)) & 1) << k;
    return v;
}

static inline unsigned gpm_fxt1_texel(const unsigned char *blk, int x, int y)
{
    int mode = (int)gpm_fxt1_bits(blk, 125, 3), t = (x & 3) + 4 * y + (x >= 4 ? 16 : 0);
    unsigned c, c0, c1;
    int r, g, b, idx;
    if (mode < 2) {                     /* CC_HI */
        idx = (int)gpm_fxt1_bits(blk, 3 * t, 3);
        if (idx == 7)
            return 0;
        c0 = gpm_fxt1_bits(blk, 96, 15);
        c1 = gpm_fxt1_bits(blk, 111, 15);
        if (idx == 0) {
            b = gpm_up5(c0); g = gpm_up5(c0 >> 5); r = gpm_up5(c0 >> 10);
        } else if (idx == 6) {
            b = gpm_up5(c1); g = gpm_up5(c1 >> 5); r = gpm_up5(c1 >> 10);
        } else {
            b = ((6 - idx) * gpm_up5(c0) + idx * gpm_up5(c1) + 3) / 6;
            g = ((6 - idx) * gpm_up5(c0 >> 5) + idx * gpm_up5(c1 >> 5) + 3) / 6;
            r = ((6 - idx) * gpm_up5(c0 >> 10) + idx * gpm_up5(c1 >> 10) + 3) / 6;
        }
    } else if (mode == 2) {             /* CC_CHROMA */
        idx = (int)gpm_fxt1_bits(blk, 2 * t, 2);
        c = gpm_fxt1_bits(blk, 64 + 15 * idx, 15);
        b = gpm_up5(c); g = gpm_up5(c >> 5); r = gpm_up5(c >> 10);
    } else {
        return 0;
    }
    return 0xff000000u | (unsigned)r << 16 | (unsigned)g << 8 | (unsigned)b;
}

/* ---- DOT3 as a byte ------------------------------------------------------------
 * gpm_dot3 rounded to the 8-bit value a framebuffer holds. (The ICD's own
 * fxd3_dot8 computes the same rounded value in integers.) */
static inline int gpm_dot3_u8(const unsigned char a[3], const unsigned char b[3], int scale)
{
    return gpm_u8(gpm_dot3(a, b, scale));
}

/* ---- CRC-32 (zlib's crc32: reflected polynomial 0xEDB88320, initial value and
 * final XOR ~0) - each read-back frame's fingerprint in the RESULT, so the host
 * compares two runs with Python's zlib.crc32 on the dumped bytes. ---------------- */
static inline unsigned gpm_crc32(unsigned crc, const unsigned char *p, size_t n)
{
    int k;
    crc = ~crc;
    while (n--) {
        crc ^= *p++;
        for (k = 0; k < 8; k++)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

/* ---- triangle coverage, to the pixel ------------------------------------------------
 * Where the sample point (px, py) lies against the triangle a, b, c (window
 * coordinates, either winding): 1 strictly inside, 0 outside (or a degenerate
 * triangle - it covers nothing, GL 1.2 section 3.5.1), -1 exactly on an edge,
 * where the rasteriser's tie-break rule decides and a check must accept either.
 * Exact - no rounding at all - while every coordinate is a multiple of 1/64
 * under 2^20: the edge functions are then sums of products that a double holds
 * without loss. The draw tests' meshes keep to that, and their cells are w x h
 * with w - h odd, so no pixel centre (x + 1/2, y + 1/2) lies on a cell's
 * diagonal: every pixel has exactly one owner. */
static inline int gpm_tri_side(const double a[2], const double b[2], const double c[2], double px,
                               double py)
{
    double e0 = (b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0]);
    double e1 = (c[0] - b[0]) * (py - b[1]) - (c[1] - b[1]) * (px - b[0]);
    double e2 = (a[0] - c[0]) * (py - c[1]) - (a[1] - c[1]) * (px - c[0]);
    double area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    if (area == 0.0)
        return 0;
    if (area < 0.0) {
        e0 = -e0;
        e1 = -e1;
        e2 = -e2;
    }
    if (e0 < 0.0 || e1 < 0.0 || e2 < 0.0)
        return 0;
    if (e0 == 0.0 || e1 == 0.0 || e2 == 0.0)
        return -1;
    return 1;
}

/* the facing of a triangle in window coordinates: 1 = counter-clockwise (GL's
 * default FRONT face), 0 = clockwise (back), -1 = degenerate */
static inline int gpm_tri_ccw(const double a[2], const double b[2], const double c[2])
{
    double area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    return area > 0.0 ? 1 : area < 0.0 ? 0 : -1;
}

/* the provoking vertex of triangle k of a primitive (GL 1.2 table 2.12, flat
 * shading): the LAST vertex of each independent triangle (3k + 2); for a
 * TRIANGLE_STRIP and a TRIANGLE_FAN, vertex k + 2 */
enum { GPM_TRIANGLES, GPM_STRIP, GPM_FAN };

static inline int gpm_provoking(int prim, int k)
{
    return prim == GPM_TRIANGLES ? 3 * k + 2 : k + 2;
}

/* the three element positions of triangle k of a primitive (GL 1.2 section
 * 2.6.1: a strip's odd triangles are (k+1, k, k+2), keeping one winding; a
 * fan's are (0, k+1, k+2)) */
static inline void gpm_tri_elems(int prim, int k, int e[3])
{
    if (prim == GPM_TRIANGLES) {
        e[0] = 3 * k;
        e[1] = 3 * k + 1;
        e[2] = 3 * k + 2;
    } else if (prim == GPM_STRIP) {
        e[0] = (k & 1) ? k + 1 : k;
        e[1] = (k & 1) ? k : k + 1;
        e[2] = k + 2;
    } else {
        e[0] = 0;
        e[1] = k + 1;
        e[2] = k + 2;
    }
}

/* ---- stencil (GL 1.2 section 4.1.5; EXT_stencil_wrap) --------------------------------
 * the new stencil value of one op on s, with `bits` stencil bitplanes and the
 * write mask applied (bits the mask leaves out keep s's) */
enum { GPM_S_KEEP, GPM_S_ZERO, GPM_S_REPLACE, GPM_S_INCR, GPM_S_DECR, GPM_S_INVERT,
       GPM_S_INCR_WRAP, GPM_S_DECR_WRAP };

static inline int gpm_stencil_op(int op, int s, int ref, int bits, unsigned wmask)
{
    int max = bits >= 8 ? 255 : (1 << bits) - 1, v;
    switch (op) {
    case GPM_S_ZERO:      v = 0; break;
    case GPM_S_REPLACE:   v = ref & max; break;
    case GPM_S_INCR:      v = s < max ? s + 1 : max; break;
    case GPM_S_DECR:      v = s > 0 ? s - 1 : 0; break;
    case GPM_S_INVERT:    v = ~s & max; break;
    case GPM_S_INCR_WRAP: v = (s + 1) & max; break;
    case GPM_S_DECR_WRAP: v = (s - 1) & max; break;
    default:              v = s; break;
    }
    return (int)(((unsigned)s & ~wmask & (unsigned)max) | ((unsigned)v & wmask & (unsigned)max));
}

/* the stencil test: (ref & mask) FUNC (s & mask) */
enum { GPM_F_NEVER, GPM_F_LESS, GPM_F_EQUAL, GPM_F_LEQUAL, GPM_F_GREATER, GPM_F_NOTEQUAL,
       GPM_F_GEQUAL, GPM_F_ALWAYS };

static inline int gpm_stencil_pass(int func, int ref, int s, unsigned mask)
{
    unsigned r = (unsigned)ref & mask, v = (unsigned)s & mask;
    switch (func) {
    case GPM_F_NEVER:    return 0;
    case GPM_F_LESS:     return r < v;
    case GPM_F_EQUAL:    return r == v;
    case GPM_F_LEQUAL:   return r <= v;
    case GPM_F_GREATER:  return r > v;
    case GPM_F_NOTEQUAL: return r != v;
    case GPM_F_GEQUAL:   return r >= v;
    default:             return 1;
    }
}

/* ---- MD5 (RFC 1321): the evidence of which ICD build ran - glprobe hashes every
 * GL-stack module it finds loaded (the RESULT's "modules"). Here, not in
 * glprobe.c, so the host tests hold it against hashlib. -------------------------- */
typedef struct { unsigned a, b, c, d, n[2]; unsigned char buf[64]; } gpm_md5;

static inline void gpm_md5_block(gpm_md5 *m, const unsigned char *p)
{
    static const unsigned T[64] = {
        0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613,
        0xfd469501, 0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193,
        0xa679438e, 0x49b40821, 0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa, 0xd62f105d,
        0x02441453, 0xd8a1e681, 0xe7d3fbc8, 0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed,
        0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a, 0xfffa3942, 0x8771f681, 0x6d9d6122,
        0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70, 0x289b7ec6, 0xeaa127fa,
        0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665, 0xf4292244,
        0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1,
        0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb,
        0xeb86d391 };
    static const int S[16] = { 7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21 };
    unsigned x[16], a = m->a, b = m->b, c = m->c, d = m->d, t, f;
    int i, g, s;
    for (i = 0; i < 16; i++)
        x[i] = (unsigned)p[4 * i] | (unsigned)p[4 * i + 1] << 8 | (unsigned)p[4 * i + 2] << 16 |
               (unsigned)p[4 * i + 3] << 24;
    for (i = 0; i < 64; i++) {
        s = S[(i / 16) * 4 + (i & 3)];
        if (i < 16) { f = (b & c) | (~b & d); g = i; }
        else if (i < 32) { f = (b & d) | (c & ~d); g = (5 * i + 1) & 15; }
        else if (i < 48) { f = b ^ c ^ d; g = (3 * i + 5) & 15; }
        else { f = c ^ (b | ~d); g = (7 * i) & 15; }
        t = d;
        d = c;
        c = b;
        f = a + f + T[i] + x[g];
        b = b + ((f << s) | (f >> (32 - s)));
        a = t;
    }
    m->a += a;
    m->b += b;
    m->c += c;
    m->d += d;
}

static inline void gpm_md5_init(gpm_md5 *m)
{
    m->a = 0x67452301;
    m->b = 0xefcdab89;
    m->c = 0x98badcfe;
    m->d = 0x10325476;
    m->n[0] = m->n[1] = 0;
}

static inline void gpm_md5_update(gpm_md5 *m, const unsigned char *p, unsigned len)
{
    unsigned have = m->n[0] & 63, k;
    m->n[0] += len;
    if (m->n[0] < len)
        m->n[1]++;
    while (len) {
        k = 64 - have < len ? 64 - have : len;
        memcpy(m->buf + have, p, k);
        have += k;
        p += k;
        len -= k;
        if (have == 64) {
            gpm_md5_block(m, m->buf);
            have = 0;
        }
    }
}

/* hex: 32 lower-case digits and a NUL */
static inline void gpm_md5_final(gpm_md5 *m, char hex[33])
{
    static const char dig[] = "0123456789abcdef";
    unsigned char pad[72], out[16];
    unsigned have = m->n[0] & 63, padn = have < 56 ? 56 - have : 120 - have, lo = m->n[0] << 3,
             hi = m->n[1] << 3 | m->n[0] >> 29, v[4];
    int i;
    memset(pad, 0, sizeof pad);
    pad[0] = 0x80;
    gpm_md5_update(m, pad, padn);
    for (i = 0; i < 4; i++) {
        pad[i] = (unsigned char)(lo >> (8 * i));
        pad[4 + i] = (unsigned char)(hi >> (8 * i));
    }
    gpm_md5_update(m, pad, 8);
    v[0] = m->a; v[1] = m->b; v[2] = m->c; v[3] = m->d;
    for (i = 0; i < 16; i++)
        out[i] = (unsigned char)(v[i / 4] >> (8 * (i & 3)));
    for (i = 0; i < 16; i++) {
        hex[2 * i] = dig[out[i] >> 4];
        hex[2 * i + 1] = dig[out[i] & 15];
    }
    hex[32] = 0;
}

/* ---- a deterministic generator (the scenes' "random" blocks) ------------------ */
static inline unsigned gpm_lcg(unsigned *s)
{
    *s = *s * 1103515245u + 12345u;
    return *s >> 8;
}

#endif /* GLPROBE_MATH_H */
