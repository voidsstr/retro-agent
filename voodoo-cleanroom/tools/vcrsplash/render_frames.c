/* render_frames.c - OFF-BOX picture of the voodoo-cleanroom Glide splash:
 * rasterizes vcrsplash_art.h's triangles (the exact vertices 3dfxspl3.dll
 * hands grDrawTriangle) into PPM files, Gouraud-shaded like the Voodoo's
 * iterated RGB, top-left fill rule. Not the card: no dither, no 16-bit.
 *
 *   cc -O1 -I<dir with vcrsplash_art.h> render_frames.c -o render_frames
 *   ./render_frames <w> <h> <outprefix> t1 t2 ...    -> <outprefix>_<t>.ppm
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "vcrsplash_art.h"

static vs_vert v[VS_MAX_TRIS * 3];

static float edge(const vs_vert *a, const vs_vert *b, float px, float py)
{
    return (b->x - a->x) * (py - a->y) - (b->y - a->y) * (px - a->x);
}

int main(int argc, char **argv)
{
    int w, h, i;
    unsigned char *img;
    if (argc < 5) { fprintf(stderr, "usage: %s w h prefix t...\n", argv[0]); return 2; }
    w = atoi(argv[1]); h = atoi(argv[2]);
    img = malloc((size_t)w * h * 3);
    for (i = 4; i < argc; i++) {
        unsigned t = (unsigned)atoi(argv[i]);
        vs_layout_t L = vs_layout(0, 0, (float)w, (float)h);
        int n = vs_frame(&L, t, v, VS_MAX_TRIS), k, x, y;
        char name[512];
        FILE *f;
        for (k = 0; k < w * h * 3; k++) img[k] = 0;
        for (k = 0; k < n; k++) {
            const vs_vert *a = &v[k * 3], *b = &v[k * 3 + 1], *c = &v[k * 3 + 2];
            float area = edge(a, b, c->x, c->y);
            int x0 = (int)fminf(a->x, fminf(b->x, c->x)), x1 = (int)ceilf(fmaxf(a->x, fmaxf(b->x, c->x)));
            int y0 = (int)fminf(a->y, fminf(b->y, c->y)), y1 = (int)ceilf(fmaxf(a->y, fmaxf(b->y, c->y)));
            if (area == 0.f) continue;
            for (y = y0 < 0 ? 0 : y0; y < y1 && y < h; y++)
                for (x = x0 < 0 ? 0 : x0; x < x1 && x < w; x++) {
                    float px = x + 0.5f, py = y + 0.5f;
                    float w0 = edge(b, c, px, py) / area, w1 = edge(c, a, px, py) / area, w2 = edge(a, b, px, py) / area;
                    unsigned char *p;
                    if (w0 < 0 || w1 < 0 || w2 < 0) continue;
                    p = img + ((size_t)y * w + x) * 3;
                    p[0] = (unsigned char)(w0 * a->r + w1 * b->r + w2 * c->r);
                    p[1] = (unsigned char)(w0 * a->g + w1 * b->g + w2 * c->g);
                    p[2] = (unsigned char)(w0 * a->b + w1 * b->b + w2 * c->b);
                }
        }
        snprintf(name, sizeof name, "%s_%04u.ppm", argv[3], t);
        f = fopen(name, "wb");
        fprintf(f, "P6\n%d %d\n255\n", w, h);
        fwrite(img, 1, (size_t)w * h * 3, f);
        fclose(f);
        printf("%s: %d triangles\n", name, n);
    }
    free(img);
    return 0;
}
