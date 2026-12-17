/* FXT1 encoder A/B: Mesa 6.2 (old) vs retro3dfx 0.1.98 (new), both decoded by
 * Mesa's decoder. Prints per-channel mean signed error, RMSE and PSNR, and the
 * encode time per megapixel. Run under wine (the fork's code is 32-bit). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <windows.h>
typedef void GLcontext;
int fxt1_encode(GLcontext *, unsigned, unsigned, int, const void *, int, void *, int);
int fxt1_encode_old(GLcontext *, unsigned, unsigned, int, const void *, int, void *, int);
void fxt1_decode_1(const void *, int, int, int, unsigned char *);
#define GL_RGB 0x1907
#define GL_RGBA 0x1908
typedef int (*encfn)(GLcontext *, unsigned, unsigned, int, const void *, int, void *, int);

static double now(void) { LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c); return (double)c.QuadPart / f.QuadPart; }

static unsigned rng = 12345;
static unsigned rnd(void) { rng = rng * 1103515245u + 12345u; return (rng >> 16) & 0x7fff; }

typedef struct { double mean[4], rmse[4], psnr, ms_per_mpix; int alpha_mismatch; } res_t;

static res_t run(encfn enc, const unsigned char *img, int w, int h, int comps)
{
   res_t r; int i, j, c, reps, rep; double sum[4] = {0}, sq[4] = {0}, t0, t1, tot = 0;
   unsigned char *dst = malloc((w / 8) * (h / 4) * 16);
   memset(&r, 0, sizeof r);
   reps = (int)(4.0e6 / (w * h)); if (reps < 1) reps = 1;
   t0 = now();
   for (rep = 0; rep < reps; rep++) enc(0, w, h, comps == 3 ? GL_RGB : GL_RGBA, img, w * comps, dst, (w / 8) * 16);
   t1 = now();
   r.ms_per_mpix = (t1 - t0) * 1000.0 / reps / (w * h / 1.0e6);
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) {
      unsigned char o[4]; const unsigned char *s = img + (j * w + i) * comps;
      fxt1_decode_1(dst, w, i, j, o);
      for (c = 0; c < 3; c++) { double d = (double)o[c] - s[c]; sum[c] += d; sq[c] += d * d; tot += d * d; }
      if (comps == 4) { double d = (double)o[3] - s[3]; sum[3] += d; sq[3] += d * d; if ((o[3] == 0) != (s[3] == 0 && !s[0] && !s[1] && !s[2])) r.alpha_mismatch++; }
   }
   for (c = 0; c < 4; c++) { r.mean[c] = sum[c] / (w * h); r.rmse[c] = sqrt(sq[c] / (w * h)); }
   r.psnr = tot > 0 ? 10 * log10(255.0 * 255.0 / (tot / (3.0 * w * h))) : 99.0;
   free(dst);
   return r;
}

static void report(const char *name, const unsigned char *img, int w, int h, int comps)
{
   res_t o = run(fxt1_encode_old, img, w, h, comps), n = run(fxt1_encode, img, w, h, comps);
   printf("%-22s %4dx%-4d old: mean %+6.2f %+6.2f %+6.2f rmse %6.2f %6.2f %6.2f psnr %6.2f | new: mean %+6.2f %+6.2f %+6.2f rmse %6.2f %6.2f %6.2f psnr %6.2f | ms/Mpix old %7.1f new %7.1f x%.2f",
          name, w, h, o.mean[0], o.mean[1], o.mean[2], o.rmse[0], o.rmse[1], o.rmse[2], o.psnr,
          n.mean[0], n.mean[1], n.mean[2], n.rmse[0], n.rmse[1], n.rmse[2], n.psnr, o.ms_per_mpix, n.ms_per_mpix, n.ms_per_mpix / o.ms_per_mpix);
   if (comps == 4) printf(" | alpha rmse old %.2f new %.2f, tblack mismatches old %d new %d", o.rmse[3], n.rmse[3], o.alpha_mismatch, n.alpha_mismatch);
   printf("\n");
   fflush(stdout);
}

int main(int argc, char **argv)
{
   static unsigned char img[1024 * 1024 * 4];
   int N = 64, i, j, w, h;
   /* (a) the uvid face: R = column ramp, G = row ramp, B = 51 */
   for (j = 0; j < N; j++) for (i = 0; i < N; i++) {
      unsigned char *p = img + (j * N + i) * 3;
      p[0] = (unsigned char)(255.0 * i / (N - 1) + 0.5); p[1] = (unsigned char)(255.0 * j / (N - 1) + 0.5); p[2] = 51;
   }
   report("uvid64", img, N, N, 3);
   /* (c) gradients and noise, 256x256 */
   w = h = 256;
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char *p = img + (j * w + i) * 3; p[0] = i; p[1] = j; p[2] = (i + j) / 2; }
   report("grad_rgb_diag", img, w, h, 3);
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char *p = img + (j * w + i) * 3; p[0] = p[1] = p[2] = (unsigned char)(i * 255 / (w - 1)); }
   report("grad_grey_h", img, w, h, 3);
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char *p = img + (j * w + i) * 3; double a = i / 255.0, b = j / 255.0; p[0] = (unsigned char)(255 * a * (1 - b)); p[1] = (unsigned char)(255 * b); p[2] = (unsigned char)(255 * (1 - a)); }
   report("grad_bilinear", img, w, h, 3);
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char *p = img + (j * w + i) * 3; p[0] = rnd() & 255; p[1] = rnd() & 255; p[2] = rnd() & 255; }
   report("noise_full", img, w, h, 3);
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char *p = img + (j * w + i) * 3; int n = (int)(rnd() % 17) - 8; p[0] = (unsigned char)(i / 2 + 40 + n); p[1] = (unsigned char)(j / 2 + 40 + n); p[2] = (unsigned char)(100 + n); }
   report("grad+noise8", img, w, h, 3);
   /* RGBA with transparent-black cut-outs (MIXED1 / HI path) */
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char *p = img + (j * w + i) * 4; int hole = ((i / 3) + (j / 5)) % 4 == 0; p[0] = hole ? 0 : i; p[1] = hole ? 0 : j; p[2] = hole ? 0 : 80; p[3] = hole ? 0 : 255; }
   report("rgba_cutout", img, w, h, 4);
   /* RGBA with true alpha (ALPHA path, Mesa's encoder in both) */
   for (j = 0; j < h; j++) for (i = 0; i < w; i++) { unsigned char *p = img + (j * w + i) * 4; p[0] = i; p[1] = j; p[2] = 80; p[3] = (unsigned char)(i ^ j); }
   report("rgba_truealpha", img, w, h, 4);
   /* (b) real game textures: raw RGBA files named on the command line as path:w:h */
   for (i = 1; i < argc; i++) {
      char path[512], *c1, *c2; FILE *f; long n; int k;
      strncpy(path, argv[i], sizeof path - 1); path[sizeof path - 1] = 0;
      c2 = strrchr(path, ':'); *c2 = 0; c1 = strrchr(path, ':'); *c1 = 0;
      w = atoi(c1 + 1); h = atoi(c2 + 1);
      f = fopen(path, "rb"); if (!f) { printf("cannot open %s\n", path); continue; }
      n = fread(img, 1, (size_t)w * h * 4, f); fclose(f);
      if (n != (long)w * h * 4) { printf("short read %s\n", path); continue; }
      for (k = 0; k < w * h; k++) { img[k * 3] = img[k * 4]; img[k * 3 + 1] = img[k * 4 + 1]; img[k * 3 + 2] = img[k * 4 + 2]; }
      { const char *b = strrchr(path, '/'); report(b ? b + 1 : path, img, w, h, 3); }
   }
   return 0;
}
