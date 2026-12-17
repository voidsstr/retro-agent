/* cross-checks the host pin (tests/native/fxt1_mesa_pin.h) against the fork's i686 build:
 * 1) pin decoder == Mesa decoder on random blocks of every mode;
 * 2) pinned old opaque encoder == fork's old encoder, byte for byte, on images;
 * 3) the fork's NEW encoder output decodes the same through both decoders. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fxt1_mesa_pin.h"   /* tests/native/, -I by run.sh */
typedef void GLcontext;
int fxt1_encode(GLcontext *, unsigned, unsigned, int, const void *, int, void *, int);
int fxt1_encode_old(GLcontext *, unsigned, unsigned, int, const void *, int, void *, int);
void fxt1_decode_1(const void *, int, int, int, unsigned char *);
static unsigned rng = 1;
static unsigned rnd(void) { rng = rng * 1103515245u + 12345u; return rng >> 8; }
int main(int argc, char **argv)
{
   static unsigned char blk[16 * 4096], img[1024 * 1024 * 4], a[1 << 19], b[1 << 19], rgb[1024 * 1024 * 3];
   long bad = 0, n = 0; int i, j, k, it;
   for (it = 0; it < 50; it++) {               /* 50 x 4096 = 204800 random blocks, 64x256 texels each run */
      for (i = 0; i < (int)sizeof blk; i++) blk[i] = rnd() & 255;
      for (j = 0; j < 2048; j++) for (i = 0; i < 64; i++) {
         unsigned char o1[4], o2[4];
         fxt1_decode_1(blk, 64, i, j, o1); fxp_decode_1(blk, 64, i, j, o2); n++;
         if (memcmp(o1, o2, 4)) bad++;
      }
   }
   printf("decoder: %ld texels of 204800 random blocks, %ld differ\n", n, bad);
   for (k = 1; k < argc; k++) {
      char path[512], *c1, *c2; FILE *f; int w, h; long diff = 0, d2 = 0;
      strcpy(path, argv[k]); c2 = strrchr(path, ':'); *c2 = 0; c1 = strrchr(path, ':'); *c1 = 0; w = atoi(c1 + 1); h = atoi(c2 + 1);
      if (w * h > 512 * 512) continue;
      f = fopen(path, "rb"); if (fread(img, 1, w * h * 4, f)) {} fclose(f);
      for (i = 0; i < w * h; i++) memcpy(rgb + 3 * i, img + 4 * i, 3);
      fxt1_encode_old(0, w, h, 0x1907, rgb, w * 3, a, (w / 8) * 16);
      for (j = 0; j < h; j += 4) for (i = 0; i < w; i += 8) {
         unsigned char in[32][4]; int l, x, c;
         for (l = 0; l < 4; l++) for (x = 0; x < 8; x++) { int t = x < 4 ? x + l * 4 : 16 + (x - 4) + l * 4; for (c = 0; c < 3; c++) in[t][c] = img[((j + l) * w + i + x) * 4 + c]; in[t][3] = 255; }
         fxp_mesa_mixed0(in, b + ((j / 4) * (w / 8) + i / 8) * 16);
      }
      { int bb, first = -1; for (bb = 0; bb < (w / 8) * (h / 4); bb++) if (memcmp(a + 16 * bb, b + 16 * bb, 16)) { diff++; if (first < 0) first = bb; }
        if (first >= 0) { int q; printf("  first diff block %d of %d:", first, (w / 8) * (h / 4)); for (q = 0; q < 16; q++) printf(" %02x", a[16 * first + q]); printf(" /"); for (q = 0; q < 16; q++) printf(" %02x", b[16 * first + q]); printf("\n"); } }
      fxt1_encode(0, w, h, 0x1907, rgb, w * 3, a, (w / 8) * 16);
      for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char o1[4], o2[4]; fxt1_decode_1(a, w, i, j, o1); fxp_decode_1(a, w, i, j, o2); d2 += memcmp(o1, o2, 4) != 0; }
      printf("%s: pinned old encoder %s fork's; new-encoder texels decoded differently by pin: %ld\n", strrchr(path, '/') + 1, diff ? "DIFFERS (blocks above) from" : "identical to", d2);
   }
   return 0;
}
