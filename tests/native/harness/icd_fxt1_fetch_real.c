/* icd_fxt1_fetch_real.c - every FXT1 texel fetch of our ICD on every
 * power-of-two level 1..64 a side, through the REAL code (fork retro3dfx-gl):
 * tests/python/test_icd_fxt1_fetch_real.py builds Mesa 6.2's FXT1 codec from
 * the fork's main/texcompress_fxt1.c (encoder + fxt1_decode_1, 32-bit longs
 * mapped as tests/python/test_icd_fxt1_codec_host.py maps them) and extracts
 * VERBATIM into fxt1_fetch_extract.inc
 *   main/texcompress_fxt1.c  fetch_texel_2d_rgba_fxt1, fetch_texel_2d_f_rgba_fxt1,
 *                            fetch_texel_2d_rgb_fxt1, fetch_texel_2d_f_rgb_fxt1
 *                            (and 0.1.106's fxt1_fetch_width)
 *   drivers/glide/fxddtex.c  fetch_rgb_fxt1, fetch_rgba_fxt1
 * with the fork's fxtexcomp.h, for 0.1.106-quality (fork 4ee3ce5) and 0.1.104
 * (fork 372aa8a).
 *
 *   A level is stored at ceil(width / 8) blocks per block row
 *   (_mesa_compressed_row_stride) and fxt1_decode_1 finds texel (i, j)'s block
 *   as (j / 4) * (width / 8) + i / 8: handed the level's true width, a level
 *   narrower than 8 and taller than 4 (4x8, 2x16 - the small mipmaps of a tall
 *   texture) reads row 4 and below from the first block row. 0.1.106 hands
 *   every fetch the width rounded up to a block, as fxtc_unforce_level has
 *   since 0.1.92 (fxtexcomp.h fxtc_fxt1_row_width).
 *
 * Each level holds one flat colour per 8x4 block, so a texel that decodes to
 * another block's colour is plainly wrong (FXT1 is lossy: a tolerance of 12
 * per channel; flat blocks round-trip far closer). Output, per fetch:
 *   "fetch <name> <w> <h> bad <0|1>" for every level, then "done".
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fxtexcomp.h"

typedef unsigned char GLubyte;
typedef GLubyte GLchan;
typedef int GLint;
typedef unsigned int GLuint;
typedef float GLfloat;
#define RCOMP 0
#define GCOMP 1
#define BCOMP 2
#define ACOMP 3
#define INLINE inline
#define CHAN_TO_FLOAT(c) ((GLfloat) (c) * (1.0F / 255.0F))

struct gl_texture_image {             /* the fields the fetches read */
   GLint Width, Height;
   void *Data;
   void *DriverData;
};
typedef struct {                       /* fxdrv.h tfxMipMapLevel, as far as the fetches read it */
   GLint width, height;
   GLint wScale, hScale;
} tfxMipMapLevel;
#define FX_MIPMAP_DATA(img) ((tfxMipMapLevel *) (img)->DriverData)

int fxt1_encode(void *ctx, unsigned int width, unsigned int height, int srcFormat,
                const void *source, int srcRowStride, void *dest, int destRowStride);
void fxt1_decode_1(const void *texture, int width, int i, int j, unsigned char *rgba);

#include "fxt1_fetch_extract.inc"

typedef void (*chan_fetch)(const struct gl_texture_image *, GLint, GLint, GLint, GLchan *);
typedef void (*float_fetch)(const struct gl_texture_image *, GLint, GLint, GLint, GLfloat *);

static const struct { const char *name; chan_fetch c; float_fetch f; int rgb; } FETCH[] = {
   { "mesa_rgba",   fetch_texel_2d_rgba_fxt1,   NULL, 0 },
   { "mesa_f_rgba", NULL, fetch_texel_2d_f_rgba_fxt1, 0 },
   { "mesa_rgb",    fetch_texel_2d_rgb_fxt1,    NULL, 1 },
   { "mesa_f_rgb",  NULL, fetch_texel_2d_f_rgb_fxt1,  1 },
   { "fx_rgb",      fetch_rgb_fxt1,             NULL, 1 },
   { "fx_rgba",     fetch_rgba_fxt1,            NULL, 0 },
};

int main(void)
{
   int w, h, x, y, f;
   for (w = 1; w <= 64; w <<= 1) for (h = 1; h <= 64; h <<= 1) {
      static unsigned char src[64 * 64 * 3], dst[8 * 16 * 16];
      struct gl_texture_image img;
      tfxMipMapLevel mml;
      for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
         const int b = (y / 4) * 8 + x / 8;
         src[(y * w + x) * 3 + 0] = (unsigned char) (b * 37 % 256);
         src[(y * w + x) * 3 + 1] = (unsigned char) (255 - b * 53 % 256);
         src[(y * w + x) * 3 + 2] = (unsigned char) (b * 91 % 256);
      }
      memset(dst, 0, sizeof dst);
      /* stored as Mesa stores a level: ceil(w / 8) blocks a block row */
      fxt1_encode(NULL, w, h, 0x1907, src, w * 3, dst, ((w + 7) / 8) * 16);
      memset(&img, 0, sizeof img);
      img.Width = w; img.Height = h; img.Data = dst; img.DriverData = &mml;
      mml.width = w; mml.height = h; mml.wScale = mml.hScale = 1;
      for (f = 0; f < (int) (sizeof FETCH / sizeof FETCH[0]); f++) {
         int bad = 0;
         for (y = 0; y < h; y++) for (x = 0; x < w; x++) {
            int c, t[4];
            if (FETCH[f].c) {
               GLchan v[4] = { 0, 0, 0, 0 };
               FETCH[f].c(&img, x, y, 0, v);
               for (c = 0; c < 4; c++) t[c] = v[c];
            } else {
               GLfloat v[4] = { 0, 0, 0, 0 };
               FETCH[f].f(&img, x, y, 0, v);
               for (c = 0; c < 4; c++) t[c] = (int) (v[c] * 255.0f + 0.5f);
            }
            for (c = 0; c < 3; c++)
               bad |= abs(t[c] - src[(y * w + x) * 3 + c]) > 12;
            if (FETCH[f].rgb)
               bad |= t[3] != 255;
         }
         printf("fetch %s %d %d bad %d\n", FETCH[f].name, w, h, bad);
      }
   }
   printf("done\n");
   return 0;
}
