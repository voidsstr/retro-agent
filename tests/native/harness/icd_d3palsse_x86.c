/* icd_d3palsse_x86.c - runs the ICD 0.1.105 candidate's DOT3 palette builders
 * (RETROGL_D3PALSSE: fork retro3dfx-gl fxd3psse.h fxd3s_build and
 * fxd3s_build_ratio) AS MINGW COMPILES THEM FOR THE ICD, and compares every
 * palette with fxd3pal.h's integer builders compiled into the same object.
 *
 * Driven by tests/python/test_icd_d3palsse_source.py, which compiles
 * icd_d3palsse_x86_obj.c with i686-w64-mingw32-gcc and the ICD's flags,
 * turns that COFF object into ELF (objcopy -I pe-i386 -O elf32-i386: the
 * same instructions and relocations), writes DOOM 3's palette and its
 * normalisation-cube texels into icd_d3palsse_fix.h, and links the lot as a
 * 32-bit FREESTANDING program (gcc -m32 -ffreestanding, ld -m elf_i386
 * -nostdlib: the host has no 32-bit libc). Both sides are cdecl; mingw's
 * names carry a leading underscore.
 *
 * Every call into a builder goes through tcall(), which loads MXCSR, makes the
 * call with the stack at 0, 4, 8 or 12 mod 16 (Windows promises only 4), and
 * right after it reads MXCSR and the x87 environment back: MMX and the x87 share
 * one register file, and a builder that returned without emms would leave every
 * x87 register in use for the ICD's float returns (st(0)). Before any of that,
 * a control shows that this check can see it: one MMX instruction without emms
 * must leave the tag word full.
 *
 * The checks (a few failures are printed, all are counted):
 *   - the CPU check reports SSE and MMX here;
 *   - every sum s in [-196000, 196000] through fxd3s_build and every s in
 *     [-1000, 66000] against every z in [32, 255] through fxd3s_build_ratio,
 *     in six MXCSR settings (four rounding modes, FTZ + DAZ), every stack
 *     offset: the reference's entries, MXCSR's control bits kept, the x87
 *     stack empty and its control word kept after every call;
 *   - DOOM 3's palette against every cube texel and a light lattice, and
 *     10,240,000 random (normal, light) pairs per builder;
 *   - the output at every 4-byte offset, nothing outside it written;
 *   - every cache slot 16-byte aligned and inside its slot at every offset the
 *     cache's type allows, and a palette built from it the reference's.
 *
 *   exit 0  every check passed ("RESULT PASS")
 *   exit 1  a check failed ("RESULT FAIL <n>")
 *   exit 2  the control failed: an MMX instruction without emms left the x87
 *           tag word empty, so this host cannot judge emms at all
 */
#include "icd_d3palsse_fix.h"   /* fix_d3pal[256], fix_keys[6144] */

typedef unsigned int u32;

/* the mingw object (icd_d3palsse_x86_obj.c) */
extern void h_build(const float *, u32, u32, u32, u32 *) __asm__("_h_build");
extern void h_build_ratio(const float *, u32, u32, u32, u32 *) __asm__("_h_build_ratio");
extern void h_ref_build(const int *, u32, u32, u32, u32 *) __asm__("_h_ref_build");
extern void h_ref_build_ratio(const int *, u32, u32, u32, u32 *) __asm__("_h_ref_build_ratio");
extern void h_decode(const u32 *, float *, int *) __asm__("_h_decode");
extern void h_fill_sums(float *, int *, int, int) __asm__("_h_fill_sums");
extern u32 h_flat_z(int, int, int) __asm__("_h_flat_z");
extern int h_cpu_sse(void) __asm__("_h_cpu_sse");
extern u32 h_cache_size(void) __asm__("_h_cache_size");
extern u32 h_cache_align(void) __asm__("_h_cache_align");
extern float *h_slot(void *, int) __asm__("_h_slot");
extern float *h_slot_raw(void *, int) __asm__("_h_slot_raw");
extern const float *h_normals(void *, const u32 *, unsigned long, int *) __asm__("_h_normals");

/* ---- the program's own runtime: no libc --------------------------------- */

static void
sys_exit(int code)
{
   __asm__ volatile("int $0x80" :: "a"(1), "b"(code) : "memory");
   for (;;)
      ;
}

static void
sys_write(const char *s, int n)
{
   int r;
   __asm__ volatile("int $0x80" : "=a"(r) : "a"(4), "b"(1), "c"(s), "d"(n) : "memory");
   (void) r;
}

static void
put(const char *s)
{
   int n = 0;
   while (s[n])
      n++;
   sys_write(s, n);
}

static void
put_dec(long v)
{
   char b[24];
   int i = 23, neg = v < 0;
   unsigned long u = neg ? (unsigned long) -v : (unsigned long) v;
   b[i] = 0;
   do {
      b[--i] = (char) ('0' + u % 10u);
      u /= 10u;
   } while (u);
   if (neg)
      b[--i] = '-';
   put(b + i);
}

static void
put_hex(u32 v)
{
   char b[11];
   int i;
   b[0] = '0';
   b[1] = 'x';
   for (i = 0; i < 8; i++)
      b[2 + i] = "0123456789abcdef"[(v >> (28 - 4 * i)) & 15u];
   b[10] = 0;
   put(b);
}

/* GCC may emit these for loops and copies even when freestanding */
void *memset(void *d, int c, unsigned long n);
void *
memset(void *d, int c, unsigned long n)
{
   unsigned char *p = d;
   while (n--)
      *p++ = (unsigned char) c;
   return d;
}

void *memcpy(void *d, const void *s, unsigned long n);
void *
memcpy(void *d, const void *s, unsigned long n)
{
   unsigned char *p = d;
   const unsigned char *q = s;
   while (n--)
      *p++ = *q++;
   return d;
}

static u32 rng = 0x2545F491u;
static u32
rnd(void)
{
   rng ^= rng << 13;
   rng ^= rng >> 17;
   rng ^= rng << 5;
   return rng;
}

/* ---- the trampoline ------------------------------------------------------ */

/* tcall(fn, mis, csr, out, a0..a4): MXCSR = csr; calls fn(a0..a4) with %esp
 * = mis mod 16 at the call instruction; then stores MXCSR (out[0]) and the
 * x87 control word (out[1]) and tag word (out[2]) as they are right after
 * the call, and puts the environment back (fnstenv masks the exceptions) */
extern void tcall(void *fn, u32 mis, u32 csr, u32 *out, u32 a0, u32 a1, u32 a2, u32 a3, u32 a4);
__asm__(
   ".text\n"
   ".globl tcall\n"
   "tcall:\n"
   "   pushl %ebp\n"
   "   movl  %esp, %ebp\n"
   "   pushl %ebx\n"
   "   pushl %esi\n"
   "   pushl %edi\n"
   "   subl  $96, %esp\n"               /* -108(%ebp) .. -13(%ebp): scratch */
   "   ldmxcsr 16(%ebp)\n"
   "   andl  $-16, %esp\n"
   "   addl  12(%ebp), %esp\n"          /* mis: 0, 4, 8 or 12 */
   "   movl  24(%ebp), %eax\n   movl %eax, 0(%esp)\n"
   "   movl  28(%ebp), %eax\n   movl %eax, 4(%esp)\n"
   "   movl  32(%ebp), %eax\n   movl %eax, 8(%esp)\n"
   "   movl  36(%ebp), %eax\n   movl %eax, 12(%esp)\n"
   "   movl  40(%ebp), %eax\n   movl %eax, 16(%esp)\n"
   "   call  *8(%ebp)\n"
   "   movl  20(%ebp), %ecx\n"
   "   stmxcsr 0(%ecx)\n"
   "   leal  -108(%ebp), %esp\n"        /* the environment above %esp */
   "   fnstenv 0(%esp)\n"
   "   movzwl 0(%esp), %eax\n"          /* control word */
   "   movl  %eax, 4(%ecx)\n"
   "   movzwl 8(%esp), %eax\n"          /* tag word */
   "   movl  %eax, 8(%ecx)\n"
   "   fldenv 0(%esp)\n"
   "   leal  -12(%ebp), %esp\n"
   "   popl  %edi\n"
   "   popl  %esi\n"
   "   popl  %ebx\n"
   "   popl  %ebp\n"
   "   ret\n");

/* the control: the tag word after one MMX instruction without emms (all
 * registers in use: not 0xffff), and after emms (0xffff) */
static void
mmx_control(u32 *without, u32 *with)
{
   unsigned short env[14];
   __asm__ volatile("movd %%eax, %%mm0\n\t"
                    "fnstenv %0\n\t"
                    "fldenv %0\n\t" : "=m"(env) : "a"(5) : "memory");
   *without = env[4];
   __asm__ volatile("emms\n\t"
                    "fnstenv %0\n\t"
                    "fldenv %0\n\t" : "=m"(env) :: "memory");
   *with = env[4];
}

static const struct { const char *name; u32 csr; } csr_modes[6] = {
   { "nearest", 0x1F80u }, { "down", 0x3F80u }, { "up", 0x5F80u },
   { "toward zero", 0x7F80u }, { "nearest + FTZ + DAZ", 0x9FC0u },
   { "toward zero + FTZ + DAZ", 0xFFC0u },
};

static unsigned long g_fail, g_calls, g_state_bad;
static u32 g_cw0;

static void
fail(const char *what, long a, long b, u32 got, u32 want)
{
   if (g_fail++ < 8) {
      put("FAIL ");
      put(what);
      put(" ");
      put_dec(a);
      put(" ");
      put_dec(b);
      put(": ");
      put_hex(got);
      put(" want ");
      put_hex(want);
      put("\n");
   }
}

/* one builder call through the trampoline, its state checked */
static void
build(int ratio, const float *n, u32 lr, u32 lg, u32 lb, u32 *dst, u32 csr)
{
   u32 st[3], mis = (u32) (g_calls++ & 3u) * 4u;
   tcall(ratio ? (void *) h_build_ratio : (void *) h_build, mis, csr, st,
         (u32) n, lr, lg, lb, (u32) dst);
   if ((st[0] & ~0x3Fu) != (csr & ~0x3Fu) || st[1] != g_cw0 || st[2] != 0xffffu) {
      if (g_state_bad++ < 4) {
         put("FAIL state after a builder call: mxcsr ");
         put_hex(st[0]);
         put(" (set ");
         put_hex(csr);
         put("), x87 control ");
         put_hex(st[1]);
         put(" (was ");
         put_hex(g_cw0);
         put("), tag ");
         put_hex(st[2]);
         put("\n");
      }
      g_fail++;
   }
}

static unsigned long
diff256(const u32 *a, const u32 *b, long *first)
{
   unsigned long d = 0;
   int i;
   for (i = 0; i < 256; i++)
      if (a[i] != b[i] && d++ == 0)
         *first = i;
   return d;
}

static float nf[768] __attribute__((aligned(16)));
static int ni[1024];
static u32 ref[256], out[256];

static void
ok(const char *what, unsigned long n, const char *unit)
{
   put("ok ");
   put(what);
   put(": ");
   put_dec((long) n);
   put(" ");
   put(unit);
   put("\n");
}

static void
sweep_plain(void)
{
   const int lo = -196000, hi = 196000;
   unsigned long sums = 0, bad = 0, before = g_fail;
   int m, s0;
   for (m = 0; m < 6; m++)
      for (s0 = lo; s0 <= hi; s0 += 256) {
         long first = 0;
         unsigned long d;
         h_fill_sums(nf, ni, s0, hi);
         h_ref_build(ni, 128, 128, 128, ref);
         build(0, nf, 128, 128, 128, out, csr_modes[m].csr);
         d = diff256(out, ref, &first);
         if (d) {
            bad += d;
            fail(csr_modes[m].name, s0 + first, 0, out[first], ref[first]);
         }
         sums += s0 + 255 > hi ? (unsigned long) (hi - s0 + 1) : 256u;
      }
   if (sums != (unsigned long) (hi - lo + 1) * 6u)
      fail("plain sweep count", (long) sums, 0, 0, 0);
   if (!bad && g_fail == before)
      ok("plain builder, every sum in [-196000, 196000] x 6 MXCSR settings x 4 stack offsets",
         sums, "sums, 0 differences");
}

static int z_light[256];

static void
sweep_ratio(void)
{
   const int lo = -1000, hi = 66000;
   unsigned long cells = 0, bad = 0, before = g_fail;
   int g, b, z, found = 0, m, s0;
   for (z = 0; z < 256; z++)
      z_light[z] = -1;
   for (b = 0; b < 256; b++)
      for (g = 0; g < 256; g++) {
         z = (int) h_flat_z(1, 2 * g - 255, 2 * b - 255);
         if (z < 32 || z > 255) {
            fail("fxd3p_flat_z out of [32, 255]", g, b, (u32) z, 0);
            return;
         }
         if (z_light[z] < 0) {
            z_light[z] = (g << 8) | b;
            found++;
         }
      }
   if (found != 224) {
      fail("lights for every z", found, 224, 0, 0);
      return;
   }
   for (m = 0; m < 6; m++)
      for (z = 32; z < 256; z++) {
         u32 lg = (u32) z_light[z] >> 8, lb = (u32) z_light[z] & 255u;
         for (s0 = lo; s0 <= hi; s0 += 256) {
            long first = 0;
            unsigned long d;
            h_fill_sums(nf, ni, s0, hi);
            h_ref_build_ratio(ni, 128, lg, lb, ref);
            build(1, nf, 128, lg, lb, out, csr_modes[m].csr);
            d = diff256(out, ref, &first);
            if (d) {
               bad += d;
               fail(csr_modes[m].name, s0 + first, z, out[first], ref[first]);
            }
            cells += s0 + 255 > hi ? (unsigned long) (hi - s0 + 1) : 256u;
         }
      }
   if (cells != (unsigned long) (hi - lo + 1) * 224u * 6u)
      fail("ratio sweep count", (long) cells, 0, 0, 0);
   if (!bad && g_fail == before)
      ok("ratio builder, every sum in [-1000, 66000] x every z in [32, 255] x 6 MXCSR settings "
         "x 4 stack offsets", cells, "(s, z) pairs, 0 differences");
}

static void
doom3_and_random(void)
{
   static u32 src[256];
   unsigned long pals = 0, pairs = 0, before = g_fail;
   int k, i, r;
   u32 lr, lg, lb, key;
   h_decode(fix_d3pal, nf, ni);
   for (k = 0; k < 6144 + 4096; k++) {
      if (k < 6144)
         key = fix_keys[k];
      else
         key = ((u32) ((k - 6144) >> 8) * 17u << 16) | ((u32) (((k - 6144) >> 4) & 15) * 17u << 8)
             | ((u32) ((k - 6144) & 15) * 17u);
      lr = key >> 16;
      lg = (key >> 8) & 255u;
      lb = key & 255u;
      for (r = 0; r < 2; r++) {
         long first = 0;
         if (r)
            h_ref_build_ratio(ni, lr, lg, lb, ref);
         else
            h_ref_build(ni, lr, lg, lb, ref);
         build(r, nf, lr, lg, lb, out, 0x1F80u);
         if (diff256(out, ref, &first))
            fail(r ? "doom3 ratio" : "doom3 plain", (long) key, first, out[first], ref[first]);
         pals++;
      }
   }
   if (g_fail == before)
      ok("DOOM 3's palette x 6144 cube texels + 4096 lattice lights, both builders", pals,
         "palettes, 0 differences");
   before = g_fail;
   for (k = 0; k < 40000; k++) {
      key = rnd();
      for (i = 0; i < 256; i++)
         src[i] = rnd();
      h_decode(src, nf, ni);
      lr = (key >> 16) & 255u;
      lg = (key >> 8) & 255u;
      lb = key & 255u;
      for (r = 0; r < 2; r++) {
         long first = 0;
         if (r)
            h_ref_build_ratio(ni, lr, lg, lb, ref);
         else
            h_ref_build(ni, lr, lg, lb, ref);
         build(r, nf, lr, lg, lb, out, 0x1F80u);
         if (diff256(out, ref, &first))
            fail(r ? "random ratio" : "random plain", k, first, out[first], ref[first]);
      }
      pairs += 256;
   }
   if (g_fail == before)
      ok("random source tables and lights, both builders", pairs,
         "(normal, light) pairs per builder, 0 differences");
}

static void
offsets_and_cache(void)
{
   static u32 buf[256 + 16] __attribute__((aligned(16)));
   static unsigned char raw[16384 + 64] __attribute__((aligned(16)));
   static u32 pool[5][256];
   unsigned long before = g_fail, placements = 0;
   u32 size = h_cache_size(), al = h_cache_align(), off;
   int r, o, i, k, decoded;
   h_decode(fix_d3pal, nf, ni);
   for (r = 0; r < 2; r++)
      for (o = 0; o < 8; o++) {
         u32 *dst = buf + 4 + o;
         long first = 0;
         for (i = 0; i < 256 + 16; i++)
            buf[i] = 0xDEADBEEFu;
         if (r)
            h_ref_build_ratio(ni, 200, 90, 230, ref);
         else
            h_ref_build(ni, 200, 90, 230, ref);
         build(r, nf, 200, 90, 230, dst, 0x1F80u);
         if (diff256(dst, ref, &first))
            fail("output offset", o * 4, first, dst[first], ref[first]);
         for (i = 0; i < 256 + 16; i++)
            if ((buf + i < dst || buf + i >= dst + 256) && buf[i] != 0xDEADBEEFu)
               fail("written outside the output", o * 4, i, buf[i], 0xDEADBEEFu);
      }
   if (size + 64 > sizeof raw || al == 0 || al > 16) {
      fail("cache size / alignment", (long) size, (long) al, 0, 0);
      return;
   }
   for (k = 0; k < 5; k++)
      for (i = 0; i < 256; i++)
         pool[k][i] = rnd();
   for (off = 0; off < 16; off += al) {
      void *c = raw + off;
      memset(c, 0, size);
      placements++;
      for (i = 0; i < 4; i++) {
         float *p = h_slot(c, i), *base = h_slot_raw(c, i);
         if (((u32) p & 15u) != 0)
            fail("slot not 16-byte aligned", (long) off, i, (u32) p, 0);
         if (p < base || p + 768 > base + 772)
            fail("slot outside its storage", (long) off, i, (u32) p, (u32) base);
      }
      for (k = 0; k < 10; k++) {
         const float *n = h_normals(c, pool[k % 5], 1, &decoded);
         long first = 0;
         h_decode(pool[k % 5], nf, ni);
         h_ref_build(ni, 77, 180, 240, ref);
         build(0, n, 77, 180, 240, out, 0x1F80u);
         if (diff256(out, ref, &first))
            fail("palette from a cache slot", (long) off, k, out[first], ref[first]);
      }
   }
   if (g_fail == before) {
      ok("output at every 4-byte offset (8 offsets x 2 builders), nothing outside written", 16,
         "builds");
      ok("cache placements (every offset the type's alignment allows in 16 bytes), slots "
         "aligned and inside", placements, "placements");
   }
}

void cmain(void);
void
cmain(void)
{
   u32 without, with;
   unsigned short env[14];
   __asm__ volatile("fninit\n\t"
                    "fnstenv %0\n\t"
                    "fldenv %0\n\t" : "=m"(env) :: "memory");
   g_cw0 = env[0];
   mmx_control(&without, &with);
   if (without == 0xffffu || with != 0xffffu) {
      put("CONTROL FAILED: tag word ");
      put_hex(without);
      put(" after MMX without emms, ");
      put_hex(with);
      put(" after emms - this host cannot judge emms\n");
      sys_exit(2);
   }
   put("ok control: tag word ");
   put_hex(without);
   put(" after one MMX instruction without emms, ");
   put_hex(with);
   put(" after emms\n");
   if (h_cpu_sse() != 1)
      fail("fxd3s_cpu_sse on this host", h_cpu_sse(), 1, 0, 0);
   else
      ok("fxd3s_cpu_sse (CPUID leaf 1: SSE and MMX)", 1, "");
   sweep_plain();
   sweep_ratio();
   doom3_and_random();
   offsets_and_cache();
   if (!g_state_bad)
      ok("builder calls with MXCSR's control bits, the x87 control word and an empty x87 stack "
         "kept", g_calls, "calls");
   put(g_fail ? "RESULT FAIL " : "RESULT PASS ");
   put_dec((long) g_fail);
   put("\n");
   sys_exit(g_fail ? 1 : 0);
}

/* the kernel enters with %esp 16-aligned; cmain ends with sys_exit */
__asm__(".text\n.globl _start\n_start:\n\tandl $-16, %esp\n\tcall cmain\n\thlt\n");
