/*
** vcrsplash_art.h - [retro3dfx splash] the voodoo-cleanroom Glide splash, as
** pure C: no Win32, no Glide headers, no libc, no hardware access.
**
** Clean-room lane (voodoo-cleanroom; fork voidsstr/retro3dfx-glide, branch
** retro3dfx-splash). vcrsplash.c builds 3dfxspl3.dll, the splash plugin our
** h5 glide3x loads in gsst.c doSplash(); every decision about WHAT is drawn
** and WHEN the animation stops is a function here, and the retro-agent native
** test tests/native/test_vcrsplash.c includes this file (the fork clone's copy,
** else the byte-identical pin tests/native/vcrsplash_pin.h), so the test runs
** the code the DLL runs.
**
** ORIGINAL ART, ORIGINAL CODE: four flat tiles (the four VSA-100s of a Voodoo 5
** 6000) slide in from the screen corners to a 2x2 block, the wordmark
** "VOODOO CLEANROOM" is revealed letter by letter in a 5x7 block font drawn for
** this file, a gradient bar grows under it, and everything fades to black.
** Nothing is taken from 3dfx's or AmigaMerlin's splash plugins or logos; the
** plugin only implements the four-entry-point interface 3dfx's GPL gsst.c
** loads (fxsplash.h). Flat-shaded triangles only: no texture, no blending, no
** depth.
**
** Timeline (ms): tiles fly in 0-500; letters appear from 350, one every 45,
** each ramping up over 150; the bar grows 400-1000; fade 1200-1600; nothing
** is drawn at or after VS_DURATION_MS.
*/
#ifndef VCRSPLASH_ART_H
#define VCRSPLASH_ART_H

#define VS_DURATION_MS    1600u  /* the whole animation                         */
#define VS_FADE_START_MS  1200u  /* colours scale to 0 between this and the end  */
#define VS_MAX_FRAMES      400   /* hard cap on frames in a full play           */
#define VS_MIN_FRAME_MS      8u  /* a frame shorter than this sleeps the rest   */
#define VS_WALL_MS        2600u  /* stop even if the clock says otherwise later */
#define VS_SINGLE_FPS       60u  /* grSplash(frame N) renders t = N * 1000/60 ms */
#define VS_MAX_TRIS        700   /* bound on triangles in any one frame         */

#define VS_WORD          "VOODOO CLEANROOM"
#define VS_WORD_LEN       16
#define VS_GLYPH_W         5
#define VS_GLYPH_H         7
#define VS_WORD_CELLS     (VS_WORD_LEN * (VS_GLYPH_W + 1) - 1)   /* 95 */
#define VS_TILE_CELLS     10
#define VS_TILE_GAP        2
#define VS_LOGO_CELLS     (2 * VS_TILE_CELLS + VS_TILE_GAP)      /* 22 */
#define VS_BLOCK_CELLS    (VS_LOGO_CELLS + 5 + VS_GLYPH_H + 2 + 1) /* 37 */

/* One vertex as the DLL hands it to grDrawTriangle: XY at byte 0, RGB (0-255
 * floats) at byte 8 - the layout vcrsplash.c sets with grVertexLayout. */
typedef struct { float x, y, r, g, b; } vs_vert;

typedef struct {
    int   ok;                /* 0 = the rectangle is too small: draw nothing */
    float cell;              /* one font/tile cell in pixels (whole number)  */
    float logo_x, logo_y;    /* top-left of the 2x2 tile block              */
    float word_x, word_y;    /* top-left of the wordmark                    */
    float bar_cx, bar_y;     /* centre x and top y of the bar               */
    float x0, y0, x1, y1;    /* the rectangle drawn into                    */
} vs_layout_t;

/* ---- the font: rows top to bottom, bit 4 = leftmost column ------------- */
static const unsigned char vs_font[10][VS_GLYPH_H] = {
    /* V */ {0x11, 0x11, 0x11, 0x11, 0x0A, 0x0A, 0x04},
    /* O */ {0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E},
    /* D */ {0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E},
    /* C */ {0x0F, 0x10, 0x10, 0x10, 0x10, 0x10, 0x0F},
    /* L */ {0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F},
    /* E */ {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F},
    /* A */ {0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11},
    /* N */ {0x11, 0x19, 0x19, 0x15, 0x13, 0x13, 0x11},
    /* R */ {0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11},
    /* M */ {0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11},
};

/* glyph index for a wordmark character, -1 for a space or anything else */
static int vs_glyph(char c)
{
    switch (c) {
    case 'V': return 0; case 'O': return 1; case 'D': return 2; case 'C': return 3;
    case 'L': return 4; case 'E': return 5; case 'A': return 6; case 'N': return 7;
    case 'R': return 8; case 'M': return 9;
    default:  return -1;
    }
}

/* ---- colours (0-255) --------------------------------------------------- */
static const float vs_tile_rgb[4][3] = {
    {  0.f, 200.f, 180.f },   /* top left: teal      */
    {230.f,  60.f, 140.f },   /* top right: magenta  */
    {250.f, 180.f,  40.f },   /* bottom left: amber  */
    { 90.f, 200.f,  70.f },   /* bottom right: green */
};
static const float vs_word_rgb[2][3] = {
    {240.f, 240.f, 240.f },   /* "VOODOO"    */
    {  0.f, 210.f, 190.f },   /* "CLEANROOM" */
};

/* ---- arithmetic -------------------------------------------------------- */
static float vs_clamp01(float v) { return v < 0.f ? 0.f : (v > 1.f ? 1.f : v); }
static float vs_floor(float v)  /* v >= 0 in every use */
{
    int i = (int)v;
    return (float)(i > v ? i - 1 : i);
}
static float vs_ease_out(float u)    /* cubic: fast start, gentle stop */
{
    float v = 1.f - vs_clamp01(u);
    return 1.f - v * v * v;
}
/* progress of a ramp that starts at `start` ms and lasts `len` ms */
static float vs_ramp(unsigned t, unsigned start, unsigned len)
{
    if (t <= start) return 0.f;
    return vs_clamp01((float)(t - start) / (float)len);
}
/* the global fade factor: 1 until VS_FADE_START_MS, 0 at VS_DURATION_MS */
static float vs_fade(unsigned t)
{
    if (t >= VS_DURATION_MS) return 0.f;
    return 1.f - vs_ramp(t, VS_FADE_START_MS, VS_DURATION_MS - VS_FADE_START_MS);
}

/* ---- the frame-control decisions --------------------------------------- */
/* grSplash(x, y, w, h, frameNumber): 0 and ~0 play the whole animation
 * (gsst.c doSplash passes 0); any other N renders the single frame at
 * N * 1000 / VS_SINGLE_FPS ms (clamped) into the current buffer, no swap.
 * Returns 1 for a full play, else 0 with *t_ms set. */
static int vs_frame_mode(unsigned frameNumber, unsigned *t_ms)
{
    if (frameNumber == 0u || frameNumber == 0xFFFFFFFFu) { if (t_ms) *t_ms = 0; return 1; }
    if (t_ms) {
        unsigned cap = (VS_DURATION_MS * VS_SINGLE_FPS) / 1000u;
        unsigned f = frameNumber > cap ? cap : frameNumber;
        *t_ms = (f * 1000u) / VS_SINGLE_FPS;
    }
    return 0;
}
/* one more frame of a full play? now_ms = time since the first frame */
static int vs_continue(unsigned now_ms, int frames)
{
    return now_ms < VS_DURATION_MS && now_ms < VS_WALL_MS && frames < VS_MAX_FRAMES;
}
/* how long to sleep after a frame that took frame_ms (a swap that does not
 * wait for the retrace must not turn the splash into a spin) */
static unsigned vs_pace_sleep(unsigned frame_ms)
{
    return frame_ms >= VS_MIN_FRAME_MS ? 0u : VS_MIN_FRAME_MS - frame_ms;
}
/* a full play needs a back buffer to draw into */
static int vs_can_play(unsigned numColBuf) { return numColBuf >= 2u; }

/* ---- layout ------------------------------------------------------------ */
static vs_layout_t vs_layout(float x, float y, float w, float h)
{
    vs_layout_t L;
    float cw, ch, top, left;
    L.x0 = x; L.y0 = y; L.x1 = x + w; L.y1 = y + h;
    L.ok = 0; L.cell = 0.f;
    L.logo_x = L.logo_y = L.word_x = L.word_y = L.bar_cx = L.bar_y = 0.f;
    if (!(w > 0.f) || !(h > 0.f) || w > 16384.f || h > 16384.f) return L;
    cw = vs_floor(w * 0.70f / (float)VS_WORD_CELLS);
    ch = vs_floor(h * 0.80f / (float)VS_BLOCK_CELLS);
    L.cell = cw < ch ? cw : ch;
    if (L.cell < 1.f) { L.cell = 0.f; return L; }
    top  = y + vs_floor((h - (float)VS_BLOCK_CELLS * L.cell) * 0.5f);
    left = x + vs_floor((w - (float)VS_LOGO_CELLS * L.cell) * 0.5f);
    L.logo_x = left;
    L.logo_y = top;
    L.word_x = x + vs_floor((w - (float)VS_WORD_CELLS * L.cell) * 0.5f);
    L.word_y = top + (float)(VS_LOGO_CELLS + 5) * L.cell;
    L.bar_cx = x + vs_floor(w * 0.5f);
    L.bar_y  = L.word_y + (float)(VS_GLYPH_H + 2) * L.cell;
    L.ok = 1;
    return L;
}

/* ---- geometry ---------------------------------------------------------- */
static void vs_set(vs_vert *v, float x, float y, const float *rgb, float k)
{
    v->x = x; v->y = y;
    v->r = rgb[0] * k; v->g = rgb[1] * k; v->b = rgb[2] * k;
}
/* an axis-aligned quad as two triangles; colours per corner (left, right) */
static int vs_quad(vs_vert *out, int n, int max, float x0, float y0, float x1, float y1,
                   const float *rgbL, const float *rgbR, float k)
{
    vs_vert *v;
    if (n + 2 > max) return n;
    v = out + n * 3;
    vs_set(&v[0], x0, y0, rgbL, k); vs_set(&v[1], x1, y0, rgbR, k); vs_set(&v[2], x1, y1, rgbR, k);
    vs_set(&v[3], x0, y0, rgbL, k); vs_set(&v[4], x1, y1, rgbR, k); vs_set(&v[5], x0, y1, rgbL, k);
    return n + 2;
}

/* Fill out[] (room for max_tris triangles = 3*max_tris vertices) with frame
 * t_ms. Returns the triangle count; 0 when nothing is to be drawn (too small,
 * or t_ms >= VS_DURATION_MS). Every vertex lies inside L's rectangle. */
static int vs_frame(const vs_layout_t *L, unsigned t_ms, vs_vert *out, int max_tris)
{
    int n = 0, i, k, row;
    float fade = vs_fade(t_ms), c, ts;
    if (!L || !L->ok || fade <= 0.f || !out || max_tris <= 0) return 0;
    c  = L->cell;
    ts = (float)VS_TILE_CELLS * c;

    /* 1. four tiles fly in from the corners (0-500 ms), brightening */
    {
        float u = vs_ease_out(vs_ramp(t_ms, 0u, 500u));
        float k1 = (0.25f + 0.75f * u) * fade;
        for (i = 0; i < 4; i++) {
            float fx = L->logo_x + (float)((i & 1) * (VS_TILE_CELLS + VS_TILE_GAP)) * c;
            float fy = L->logo_y + (float)((i >> 1) * (VS_TILE_CELLS + VS_TILE_GAP)) * c;
            float sx = (i & 1) ? L->x1 - ts : L->x0;
            float sy = (i >> 1) ? L->y1 - ts : L->y0;
            float px = vs_floor(sx + (fx - sx) * u), py = vs_floor(sy + (fy - sy) * u);
            n = vs_quad(out, n, max_tris, px, py, px + ts, py + ts,
                        vs_tile_rgb[i], vs_tile_rgb[i], k1);
        }
    }
    /* 2. the wordmark, letter by letter (from 350 ms, one every 45) */
    for (k = 0; k < VS_WORD_LEN; k++) {
        int g = vs_glyph(VS_WORD[k]);
        float kb = vs_ramp(t_ms, 350u + 45u * (unsigned)k, 150u) * fade;
        const float *rgb = vs_word_rgb[k < 6 ? 0 : 1];
        float gx = L->word_x + (float)(k * (VS_GLYPH_W + 1)) * c;
        if (g < 0 || kb <= 0.f) continue;
        for (row = 0; row < VS_GLYPH_H; row++) {
            unsigned bits = vs_font[g][row];
            int col = 0;
            while (col < VS_GLYPH_W) {           /* merge runs of lit cells */
                int run;
                if (!(bits & (0x10u >> col))) { col++; continue; }
                for (run = col; run < VS_GLYPH_W && (bits & (0x10u >> run)); run++) ;
                n = vs_quad(out, n, max_tris,
                            gx + (float)col * c, L->word_y + (float)row * c,
                            gx + (float)run * c, L->word_y + (float)(row + 1) * c,
                            rgb, rgb, kb);
                col = run;
            }
        }
    }
    /* 3. the bar grows from the centre (400-1000 ms), magenta to amber */
    {
        float half = vs_floor((float)VS_WORD_CELLS * c * 0.5f *
                              vs_ease_out(vs_ramp(t_ms, 400u, 600u)));
        if (half >= 1.f)
            n = vs_quad(out, n, max_tris, L->bar_cx - half, L->bar_y,
                        L->bar_cx + half, L->bar_y + c,
                        vs_tile_rgb[1], vs_tile_rgb[2], fade);
    }
    return n;
}

#endif /* VCRSPLASH_ART_H */
