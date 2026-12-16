/* h5_lfb_dstline.c - runs the h5 Glide's GCC LFB-write row copies (glfb.c
 * MMX_DSTLINE4 / FPU_DSTLINE4, the asm build's grLfbWriteRegion at 32 bpp)
 * as the fork commits them, and asks the CPU whether they align their 8-byte
 * stores to the frame buffer.
 *
 * Driven by tests/python/test_h5_lfb_dstalign.py, which extracts the macro
 * TEXT from glfb.c at a fork commit (`git show`, the GCC block) into
 * h5_lfb_dstline_macros.h and builds this file as a 32-bit FREESTANDING
 * program (gcc -m32 -ffreestanding, ld -m elf_i386 -nostdlib: the host has no
 * 32-bit libc, and the macros are i386 code - %esi/%edi, movl).
 *
 * How alignment is observed: EFLAGS.AC (bit 18) is set around each macro run.
 * Linux runs ring 3 with CR0.AM on, so any misaligned access - a movq or an
 * x87 fildq/fistpq to an address that is not 8-aligned, a movl that is not
 * 4-aligned - raises #AC, delivered as SIGBUS. The handler reports the case
 * and exits 20 (MMX) / 21 (x87).
 *
 * The defect (2026-12-16 review, pre-existing in every GCC build of glfb.c):
 * the GCC macros tested `testl $1, %edi` where the MSVC and Watcom versions
 * test `edi, 4`. A dword-aligned LFB pointer never has bit 0 set, so the
 * one-dword step that 8-aligns the destination never ran: every movq/fistpq
 * of a row starting at an odd pixel was 4 mod 8 (two bus writes each). The
 * pixels were right either way - which is checked here too.
 *
 *   VARIANT 1: MMX_DSTLINE4 (+ MMX_RESET), VARIANT 2: FPU_DSTLINE4,
 *   VARIANT 3: the probe - one deliberately misaligned movq under AC, which
 *   must raise #AC (exit 22), or this host cannot judge alignment at all
 *   exit 0  every case exact, and no #AC with the destination at 0 or 4 mod 8
 *           (the source at the same offset mod 8 - the macros align only the
 *           destination, so a source the copy cannot align is run without AC)
 *   exit 10 a copy was wrong (a dword lost, moved or written outside the row)
 *   exit 20 / 21 / 22  #AC: a misaligned access in the MMX / x87 copy / the probe
 *   exit 30 the probe's misaligned movq did NOT raise #AC
 */
#include "h5_lfb_dstline_macros.h"

typedef unsigned int u32;

static void sys_exit(int code)
{
  __asm__ volatile("int $0x80" :: "a"(1), "b"(code) : "memory");
  for (;;) ;
}

static void sys_write(const char *s, int n)
{
  int r;
  __asm__ volatile("int $0x80" : "=a"(r) : "a"(4), "b"(1), "c"(s), "d"(n) : "memory");
}

struct k_sigaction { void (*handler)(int); unsigned long flags; void (*restorer)(void); u32 mask[2]; };

static int sys_rt_sigaction(int sig, const struct k_sigaction *act)
{
  int r;
  __asm__ volatile("int $0x80" : "=a"(r) : "a"(174), "b"(sig), "c"(act), "d"(0), "S"(8) : "memory");
  return r;
}

static char g_msg[96];
static int g_len;

static void put(const char *s)
{
  while (*s && g_len < (int)sizeof g_msg - 1) g_msg[g_len++] = *s++;
}

static void putn(u32 v)
{
  char t[12];
  int n = 0;
  do { t[n++] = (char)('0' + v % 10); v /= 10; } while (v);
  while (n) { char c[2] = { t[--n], 0 }; put(c); }
}

/* the case running now, set before each macro run so the handler can say it */
static void describe(const char *what, u32 src_off, u32 dst_off, u32 width)
{
  g_len = 0;
  put(what); put(" src+"); putn(src_off); put(" dst+"); putn(dst_off); put(" width "); putn(width); put("\n");
}

static void on_sigbus(int sig)
{
  (void)sig;
  sys_write("#AC (SIGBUS): misaligned access in ", 35);
  sys_write(g_msg, g_len);
  sys_exit(19 + VARIANT);
}

#define AC_ON()  __asm__ volatile("pushfl\n\torl $0x40000, (%%esp)\n\tpopfl" ::: "memory", "cc")
#define AC_OFF() __asm__ volatile("pushfl\n\tandl $0xfffbffff, (%%esp)\n\tpopfl" ::: "memory", "cc")

#define MAXW  33
#define GUARD 0xdeadbeefu
static u32 g_src[MAXW + 8] __attribute__((aligned(16)));
static u32 g_dst[MAXW + 8] __attribute__((aligned(16)));

static void run_copy(u32 *src, u32 *dst, u32 width)
{
#if VARIANT == 1
  MMX_DSTLINE4(src, dst, width);
  MMX_RESET();
#elif VARIANT == 2
  FPU_DSTLINE4(src, dst, width);
#else
  (void)src; (void)dst; (void)width;
#endif
}

/* one row: width dwords from src (byte offset src_off) to dst (byte offset
 * dst_off), with guard dwords around; returns 0 when exact */
static int one(u32 src_off, u32 dst_off, u32 width, int ac)
{
  unsigned char *sb = (unsigned char *)g_src, *db = (unsigned char *)g_dst;
  u32 i;
  for (i = 0; i < (MAXW + 8) * 4; i++) {
    sb[i] = (unsigned char)(i * 7 + 3);
    db[i] = 0xa5;
  }
  {
    u32 *src = (u32 *)(sb + 8 + src_off), *dst = (u32 *)(db + 8 + dst_off);
    for (i = 0; i < width; i++) src[i] = 0x10000u * (i + 1) + width;
    dst[-1] = GUARD;
    dst[width] = GUARD;
    describe(VARIANT == 1 ? "MMX_DSTLINE4" : "FPU_DSTLINE4", src_off, dst_off, width);
    if (ac) AC_ON();
    run_copy(src, dst, width);
    if (ac) AC_OFF();
    for (i = 0; i < width; i++)
      if (dst[i] != src[i]) return 1;
    if (dst[-1] != GUARD || dst[width] != GUARD) return 1;
    /* nothing else in the destination buffer was touched */
    for (i = 0; i < 8 + dst_off - 4; i++)
      if (db[i] != 0xa5) return 1;
    for (i = 8 + dst_off + (width + 1) * 4; i < (MAXW + 8) * 4; i++)
      if (db[i] != 0xa5) return 1;
  }
  return 0;
}

void cmain(void)
{
  static const struct k_sigaction sa = { on_sigbus, 0, 0, { 0, 0 } };
  u32 w, s, d;
  sys_rt_sigaction(7 /* SIGBUS */, &sa);
#if VARIANT == 3
  {
    static unsigned long long q[2] __attribute__((aligned(16)));
    char *p = (char *)q + 4;
    describe("probe", 0, 4, 2);
    AC_ON();
    __asm__ volatile("pxor %%mm0, %%mm0\n\tmovq %%mm0, (%0)\n\temms" :: "r"(p) : "memory");
    AC_OFF();
    sys_write("probe: a misaligned movq raised no #AC\n", 39);
    sys_exit(30);
  }
#endif
  /* exact for every source alignment (AC off: the macros do not align the source) */
  for (d = 0; d <= 4; d += 4)
    for (s = 0; s < 8; s++)
      for (w = 0; w <= MAXW; w++)
        if (one(s, d, w, 0)) {
          sys_write("copy WRONG: ", 12);
          sys_write(g_msg, g_len);
          sys_exit(10);
        }
  /* aligned: the destination at 0 and at 4 mod 8 (an odd pixel of a row), the
   * source at the same offset - with the alignment step every 8-byte access is
   * 8-aligned; without it every one is 4 mod 8 */
  for (d = 0; d <= 4; d += 4)
    for (w = 0; w <= MAXW; w++)
      if (one(d, d, w, 1)) {
        sys_write("copy WRONG under AC: ", 21);
        sys_write(g_msg, g_len);
        sys_exit(10);
      }
  sys_write("ok\n", 3);
  sys_exit(0);
}

__asm__(".text\n.globl _start\n_start:\n\tandl $-16, %esp\n\tcall cmain\n\thlt\n");
