/* hsr_jit_cost.c - what the h5 Glide culler's sample tolerance (ghsr.h
 * GHSR_JIT) costs in culling, offline. Clean-room lane.
 *
 * A 1024x768 frame (lower-left origin, LEQUAL, 16-bit Z): an irregular wall
 * mesh of ~C-pixel quads (random offset, inner vertices moved by up to C/4,
 * clipped exactly at the screen edge as Mesa's clipper leaves it) drawn at
 * z ~ 0.3, then 4000 triangles behind it (z 0.6-0.9, 2-40 px, uniform over the
 * screen). 40 frames a cell size. Prints the share of those wholly hidden
 * triangles the culler drops, and the share of tiles it bounds, at levels 2
 * and 3. Build it against two ghsr.h to compare them:
 *
 *   gcc -O2 -I<dir holding ghsr.h> voodoo-cleanroom/tools/hsr_jit_cost.c -o hsr_jit_cost
 *   ./hsr_jit_cost 48 96 160 320
 *
 * 2026-12-15, the review fix (fork retro3dfx-hsr be8c774 GHSR_JIT 0.25 ->
 * 4429ef6 1.0, so a stale aaCtrl cannot drop a visible pixel):
 *   cells   level 2 (0.25 -> 1.0)   level 3 (0.25 -> 1.0)   % of hidden triangles dropped
 *     48     0.0 ->  0.0             1.2 ->  0.7
 *     96     2.4 ->  1.5            15.0 -> 10.8
 *    160    12.7 ->  8.8            36.9 -> 28.4
 *    320    37.4 -> 28.9            61.9 -> 49.7
 * and a mesh whose quads sit exactly on the 32-pixel tile grid bounds nothing
 * at 1.0 (every tile's grown sample rectangle reaches into the next quad).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ghsr.h"

static unsigned long long rs = 12345;

static double fr(void)
{
    rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17;
    return (double)(rs >> 11) / 9007199254740992.0;
}

static void vtx(float *v, double x, double y, double z)
{
    v[0] = (float)x; v[1] = (float)y; v[2] = (float)z; v[3] = 0.0f;
}

#define MX 80

static void run(int cell, int level)
{
    static ghsr_t h;
    static float gx[MX][MX], gy[MX][MX];
    const int W = 1024, H = 768;
    long tested = 0, dropped = 0, covered = 0;
    ghsr_regs r;
    int f, i;

    rs = 12345;
    ghsr_init(&h, level, 0, 0);
    ghsr_screen(&h, W, H);
    for (f = 0; f < 40; f++) {
        float q[4][4], t[3][4];
        const double ox = -fr() * cell, oy = -fr() * cell;
        const int na = (int)((W - ox) / cell) + 2, nb = (int)((H - oy) / cell) + 2;
        int a, b;
        if (na > MX || nb > MX) { fprintf(stderr, "cell %d too small\n", cell); exit(2); }
        memset(&r, 0, sizeof(r));
        r.fbzMode = GHSR_FBZ_ENRECTCLIP | GHSR_FBZ_ENDEPTHBUFFER | (3u << GHSR_FBZ_ZFUNC_SHIFT) |
                    GHSR_FBZ_ZAWRMASK | GHSR_FBZ_YORIGIN;
        r.clipLeftRight = (unsigned)W; r.clipBottomTop = (unsigned)H;
        r.zOffset = 8; r.zEnabled = 1; r.pixelSample = 1; r.sliCount = 1;
        r.windowCoords = 1; r.auxBuffer = 1;
        ghsr_classify(&h, &r);
        ghsr_reset(&h, GHSR_WHY_CLEAR);
        for (b = 0; b < nb; b++)
            for (a = 0; a < na; a++) {
                double x = ox + a * cell + (fr() - 0.5) * cell * 0.5;
                double y = oy + b * cell + (fr() - 0.5) * cell * 0.5;
                if (x < 0) x = 0;
                if (x > W) x = W;
                if (y < 0) y = 0;
                if (y > H) y = H;
                gx[b][a] = (float)x;
                gy[b][a] = (float)y;
            }
        for (b = 0; b + 1 < nb; b++)
            for (a = 0; a + 1 < na; a++) {
                const double z = 65535 * 0.3 + fr() * 50;
                vtx(q[0], gx[b][a], gy[b][a], z);
                vtx(q[1], gx[b][a + 1], gy[b][a + 1], z + 20);
                vtx(q[2], gx[b + 1][a + 1], gy[b + 1][a + 1], z + 40);
                vtx(q[3], gx[b + 1][a], gy[b + 1][a], z + 20);
                ghsr_tri(&h, q[0], q[1], q[2], GHSR_CULL_DISABLE, 1);
                ghsr_tri(&h, q[0], q[2], q[3], GHSR_CULL_DISABLE, 1);
            }
        covered += ghsr_covered(&h);
        for (i = 0; i < 4000; i++) {
            const double cx = fr() * W, cy = fr() * H, rad = 2 + fr() * 40, z = 65535 * (0.6 + 0.3 * fr());
            int k;
            for (k = 0; k < 3; k++) {
                double x = cx + (fr() * 2 - 1) * rad, y = cy + (fr() * 2 - 1) * rad;
                if (x < 0) x = 0;
                if (x > W) x = W;
                if (y < 0) y = 0;
                if (y > H) y = H;
                vtx(t[k], x, y, z);
            }
            tested++;
            dropped += ghsr_tri(&h, t[0], t[1], t[2], GHSR_CULL_DISABLE, 1);
        }
    }
    printf("GHSR_JIT %.4f  cells %4d px  level %d: %5.1f %% of hidden triangles dropped, "
           "%5.1f %% of tiles bounded\n", GHSR_JIT, cell, level, 100.0 * dropped / tested,
           100.0 * covered / (40.0 * h.tilesX * h.tilesY));
}

int main(int argc, char **argv)
{
    int i;
    if (argc < 2) {
        fprintf(stderr, "usage: %s <cell px>...\n", argv[0]);
        return 2;
    }
    for (i = 1; i < argc; i++) {
        run(atoi(argv[i]), 2);
        run(atoi(argv[i]), 3);
    }
    return 0;
}
