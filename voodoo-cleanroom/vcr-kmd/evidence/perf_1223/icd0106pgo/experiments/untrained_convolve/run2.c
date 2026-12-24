/* reviewer harness, Mesa half: call a DLL's internal _mesa_convolve_2d_image with a minimal context */
#include "glheader.h"
#include "mtypes.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef void (*conv2d_t)(const GLcontext *, GLsizei *, GLsizei *, const GLfloat *, GLfloat *);
static unsigned s = 12345u;
static float rnd(void) { s = s * 1103515245u + 12345u; return (float)((s >> 8) & 0xffffff) * (1.0f / 16777216.0f); }
int run2(void *fn, int mode)
{
   GLcontext *ctx = calloc(1, sizeof(GLcontext));
   int fw = 7, fh = 7, W = 64, H = 64, i;
   GLsizei w = W, h = H;
   float *src = malloc(sizeof(float) * 4 * W * H), *dst = calloc(4 * W * H, sizeof(float));
   ctx->Pixel.ConvolutionBorderMode[1] = mode ? GL_CONSTANT_BORDER : GL_REDUCE;
   for (i = 0; i < 4; i++) ctx->Pixel.ConvolutionBorderColor[1][i] = 0.25f * (i + 1);
   ctx->Convolution2D.Width = fw; ctx->Convolution2D.Height = fh;
   for (i = 0; i < fw * fh * 4; i++) ctx->Convolution2D.Filter[i] = rnd() * 2.0f - 1.0f;
   for (i = 0; i < 4 * W * H; i++) src[i] = rnd();
   ((conv2d_t) fn)(ctx, &w, &h, src, dst);
   printf("mode %d out %dx%d\n", mode, (int) w, (int) h);
   for (i = 0; i < 4 * w * h; i++) { unsigned u; memcpy(&u, &dst[i], 4); printf("%08x\n", u); }
   return 0;
}
