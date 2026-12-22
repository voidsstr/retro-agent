/* SPDX-License-Identifier: MIT */
/* minigl_pe_x86.c - runs a SKELETON mglx.dll (voodoo-cleanroom/minigl) on the Linux host,
 * 32-bit and freestanding. Built and run by tests/python/test_minigl_build.py, which writes
 * mglx_dll.h next to it first.
 *
 * It does what Windows' loader does for this DLL and nothing more: maps the PE image (at its
 * preferred base, else anywhere with the base relocations applied), binds every import BY
 * NAME to the fake KERNEL32 and USER32 functions below, and calls the entry point. Then it
 * calls DllInitialize and every other export by name through the export table, through a
 * thunk that measures how many bytes each callee pops, and calls DllMain's detach. The fake
 * WriteFile collects the log; the report on stdout is what the test checks. An import the
 * fakes do not provide, an import by ordinal or a forwarded export stops it (exit code 2).
 *
 * mglx_dll.h (generated) holds the DLL's bytes (dll_img, dll_len) and the call table (calls[],
 * ncalls: each export's name and its stack pop from exports.txt).
 *
 * argv[1] picks the scenario:
 *   all        attach, DllInitialize, every export once, glBegin and glVertex3f again, detach
 *   reloc      as all, with the preferred base already taken: the image must be relocated
 *   strict     MGLX_STRICT=1: the first stub ends the process (fake ExitProcess)
 *   off        MGLX_LOG=off
 *   cap        MGLX_LOG_MAX=4096, then every export
 *   append     a log of 1000 bytes is there already
 *   restart    a log of 261000 bytes is there already (nearly full at the default cap)
 *   badswitch  MGLX_LOG_MAX=12x
 *   openfail   CreateFileA fails
 *   procexit   detach with lpReserved != NULL (process exit)
 *
 * Compile: gcc -m32 -std=gnu11 -O1 -ffreestanding -fno-builtin -fno-pie -fno-stack-protector
 * -fno-asynchronous-unwind-tables -fno-tree-loop-distribute-patterns -mno-sse -c; link: ld -m
 * elf_i386 -static -nostdlib -e _start. Linux i386 system calls only (int $0x80), no libc.
 */
#include "mglx_dll.h"

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define WINAPI __attribute__((__stdcall__))

/* ---- the host: Linux system calls ------------------------------------------------------ */
static int sys1(int n, int a)
{
    int r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a) : "memory");
    return r;
}
static int sys3(int n, int a, int b, int c)
{
    int r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a), "c"(b), "d"(c) : "memory");
    return r;
}
static void sys_exit(int code)
{
    for (;;)
        sys1(1, code);
}

void *memset(void *d, int c, unsigned n)
{
    u8 *p = d;
    while (n--)
        *p++ = (u8)c;
    return d;
}
void *memcpy(void *d, const void *s, unsigned n)
{
    u8 *p = d;
    const u8 *q = s;
    while (n--)
        *p++ = *q++;
    return d;
}

static int slen(const char *s)
{
    int n = 0;
    while (s[n])
        n++;
    return n;
}
static int seq(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return *a == *b;
}
static int sieq(const char *a, const char *b)
{
    for (;; a++, b++) {
        int x = *a, y = *b;
        if (x >= 'A' && x <= 'Z')
            x += 32;
        if (y >= 'A' && y <= 'Z')
            y += 32;
        if (x != y)
            return 0;
        if (!x)
            return 1;
    }
}

static char obuf[1 << 21];
static int on;
static void flush_out(void)
{
    int i = 0;
    while (i < on) {
        int w = sys3(4, 1, (int)(obuf + i), on - i);
        if (w <= 0)
            break;
        i += w;
    }
    on = 0;
}
static void outb(const char *s, int n)
{
    while (n--) {
        if (on == (int)sizeof obuf)
            flush_out();
        obuf[on++] = *s++;
    }
}
static void outs(const char *s)
{
    outb(s, slen(s));
}
static void outu(u32 v)
{
    char t[12];
    int n = 0;
    do
        t[n++] = (char)('0' + v % 10);
    while (v /= 10);
    while (n)
        outb(&t[--n], 1);
}
static void outx(u32 v)
{
    static const char h[] = "0123456789abcdef";
    int i;
    outs("0x");
    for (i = 28; i >= 0; i -= 4)
        outb(&h[(v >> i) & 15], 1);
}
static void fail(const char *why)
{
    outs("HARNESS-FAIL ");
    outs(why);
    outs("\n");
    flush_out();
    sys_exit(2);
}

/* ---- the scenario ------------------------------------------------------------------------ */
static const char *env_name[8], *env_val[8];
static int nenv;
static u32 prefill;        /* bytes the log file holds before this load */
static int create_fails;
static int force_reloc;     /* take the preferred base before loading */

static void setenv_(const char *n, const char *v)
{
    env_name[nenv] = n;
    env_val[nenv] = v;
    nenv++;
}

/* ---- the fake KERNEL32 and USER32 ------------------------------------------------------------ */
enum {
    F_DTLC, F_GETENV, F_GMFN, F_GMH, F_GPA, F_LL, F_CF, F_SFP, F_WF, F_FFB, F_CH, F_GPH,
    F_HA, F_HF, F_GTC, F_EP, F_QPC, F_QPF, F_USER, F_N
};
static const char *const fname[F_N] = {
    "DisableThreadLibraryCalls", "GetEnvironmentVariableA", "GetModuleFileNameA",
    "GetModuleHandleA", "GetProcAddress", "LoadLibraryA", "CreateFileA", "SetFilePointer",
    "WriteFile", "FlushFileBuffers", "CloseHandle", "GetProcessHeap", "HeapAlloc", "HeapFree",
    "GetTickCount", "ExitProcess", "QueryPerformanceCounter", "QueryPerformanceFrequency",
    "USER32"
};
static u32 ncall[F_N];
static u32 dtlc_arg;
static char logbuf[1 << 20];
static u32 loglen;          /* bytes this load wrote */
static u32 file_len;        /* the fake file's size */
static u32 writes_bad;      /* WriteFile calls that were not exactly one CRLF-ended line */
static u32 handles_open;
static char cf_path[8][300];
static u32 cf_disp[8];
static u32 tick = 1000;

static u32 WINAPI k_DisableThreadLibraryCalls(u32 h)
{
    ncall[F_DTLC]++;
    dtlc_arg = h;
    return 1;
}
static u32 WINAPI k_GetEnvironmentVariableA(const char *name, char *buf, u32 size)
{
    int i;
    ncall[F_GETENV]++;
    for (i = 0; i < nenv; i++)
        if (sieq(name, env_name[i])) {
            u32 len = (u32)slen(env_val[i]);
            if (len >= size)
                return len + 1;   /* the size it needs, terminator included */
            memcpy(buf, env_val[i], len + 1);
            return len;
        }
    return 0;
}
static u8 *base;
static u32 WINAPI k_GetModuleFileNameA(u32 h, char *buf, u32 size)
{
    const char *p = h == 0 ? "C:\\GAMES\\QUAKE2\\quake2.exe"
                  : h == (u32)base ? "C:\\GAMES\\QUAKE2\\mglx.dll" : "";
    u32 n = (u32)slen(p);
    ncall[F_GMFN]++;
    if (!size)
        return 0;
    if (n >= size)
        n = size - 1;
    memcpy(buf, p, n);
    buf[n] = 0;
    return n;
}
static u32 WINAPI k_GetModuleHandleA(const char *n)
{
    (void)n;
    ncall[F_GMH]++;
    return 0;
}
static u32 WINAPI k_GetProcAddress(u32 h, const char *n)
{
    (void)h;
    (void)n;
    ncall[F_GPA]++;
    return 0;
}
static u32 WINAPI k_LoadLibraryA(const char *n)
{
    (void)n;
    ncall[F_LL]++;
    return 0;
}
static u32 WINAPI k_CreateFileA(const char *path, u32 access, u32 share, void *sa, u32 disp,
                                u32 flags, u32 tmpl)
{
    u32 i = ncall[F_CF]++;
    (void)access;
    (void)share;
    (void)sa;
    (void)flags;
    (void)tmpl;
    if (i < 8) {
        int n = slen(path);
        if (n > 299)
            n = 299;
        memcpy(cf_path[i], path, (u32)n);
        cf_path[i][n] = 0;
        cf_disp[i] = disp;
    }
    if (create_fails)
        return 0xffffffffu;
    if (disp == 2)          /* CREATE_ALWAYS */
        file_len = 0;
    else if (disp == 4)     /* OPEN_ALWAYS */
        file_len = prefill;
    handles_open++;
    return 0x7700 + i;
}
static u32 WINAPI k_SetFilePointer(u32 h, int dist, int *high, u32 method)
{
    (void)h;
    (void)high;
    ncall[F_SFP]++;
    if (method == 2 && dist == 0)   /* FILE_END */
        return file_len;
    return 0xffffffffu;
}
static u32 WINAPI k_WriteFile(u32 h, const char *buf, u32 n, u32 *written, void *ov)
{
    u32 i, nl = 0;
    (void)h;
    (void)ov;
    ncall[F_WF]++;
    for (i = 0; i < n; i++)
        nl += buf[i] == '\n';
    if (n < 2 || buf[n - 2] != '\r' || buf[n - 1] != '\n' || nl != 1)
        writes_bad++;
    for (i = 0; i < n && loglen < sizeof logbuf; i++)
        logbuf[loglen++] = buf[i];
    file_len += n;
    if (written)
        *written = n;
    return 1;
}
static u32 WINAPI k_FlushFileBuffers(u32 h)
{
    (void)h;
    ncall[F_FFB]++;
    return 1;
}
static u32 WINAPI k_CloseHandle(u32 h)
{
    (void)h;
    ncall[F_CH]++;
    if (handles_open)
        handles_open--;
    return 1;
}
static u32 WINAPI k_GetProcessHeap(void)
{
    ncall[F_GPH]++;
    return 0x4840;
}
static u8 arena[1 << 20];
static u32 arena_used;
static void *WINAPI k_HeapAlloc(u32 heap, u32 flags, u32 size)
{
    u8 *p;
    (void)heap;
    ncall[F_HA]++;
    size = (size + 7u) & ~7u;
    if (size > sizeof arena - arena_used)
        return 0;
    p = arena + arena_used;
    arena_used += size;
    if (flags & 8u)
        memset(p, 0, size);
    return p;
}
static u32 WINAPI k_HeapFree(u32 heap, u32 flags, void *p)
{
    (void)heap;
    (void)flags;
    (void)p;
    ncall[F_HF]++;
    return 1;
}
static u32 WINAPI k_GetTickCount(void)
{
    ncall[F_GTC]++;
    return tick += 16;
}
static u32 WINAPI k_QueryPerformanceCounter(u32 *v)
{
    ncall[F_QPC]++;
    if (v)
        v[0] = tick, v[1] = 0;
    return 1;
}
static u32 WINAPI k_QueryPerformanceFrequency(u32 *v)
{
    ncall[F_QPF]++;
    if (v)
        v[0] = 1000, v[1] = 0;
    return 1;
}
static u32 WINAPI u_any4(u32 a)
{
    (void)a;
    ncall[F_USER]++;
    return 0;
}
static u32 WINAPI u_any8(u32 a, u32 b)
{
    (void)a;
    (void)b;
    ncall[F_USER]++;
    return 0;
}
static u32 WINAPI u_any12(u32 a, u32 b, u32 c)
{
    (void)a;
    (void)b;
    (void)c;
    ncall[F_USER]++;
    return 0;
}
static u32 WINAPI u_any20(u32 a, u32 b, u32 c, u32 d, u32 e)
{
    (void)a;
    (void)b;
    (void)c;
    (void)d;
    (void)e;
    ncall[F_USER]++;
    return 0;
}
static u32 u_wsprintfA(char *buf, const char *fmt, ...)   /* cdecl, as in USER32 */
{
    (void)fmt;
    ncall[F_USER]++;
    if (buf)
        buf[0] = 0;
    return 0;
}

static void report(const char *how, u32 code);
static void WINAPI k_ExitProcess(u32 code)
{
    ncall[F_EP]++;
    report("ExitProcess", code);
    flush_out();
    sys_exit((int)code);
}

static const struct {
    const char *dll, *name;
    void *fn;
} imports[] = {
    { "KERNEL32.dll", "DisableThreadLibraryCalls", (void *)k_DisableThreadLibraryCalls },
    { "KERNEL32.dll", "GetEnvironmentVariableA", (void *)k_GetEnvironmentVariableA },
    { "KERNEL32.dll", "GetModuleFileNameA", (void *)k_GetModuleFileNameA },
    { "KERNEL32.dll", "GetModuleHandleA", (void *)k_GetModuleHandleA },
    { "KERNEL32.dll", "GetProcAddress", (void *)k_GetProcAddress },
    { "KERNEL32.dll", "LoadLibraryA", (void *)k_LoadLibraryA },
    { "KERNEL32.dll", "CreateFileA", (void *)k_CreateFileA },
    { "KERNEL32.dll", "SetFilePointer", (void *)k_SetFilePointer },
    { "KERNEL32.dll", "WriteFile", (void *)k_WriteFile },
    { "KERNEL32.dll", "FlushFileBuffers", (void *)k_FlushFileBuffers },
    { "KERNEL32.dll", "CloseHandle", (void *)k_CloseHandle },
    { "KERNEL32.dll", "GetProcessHeap", (void *)k_GetProcessHeap },
    { "KERNEL32.dll", "HeapAlloc", (void *)k_HeapAlloc },
    { "KERNEL32.dll", "HeapFree", (void *)k_HeapFree },
    { "KERNEL32.dll", "GetTickCount", (void *)k_GetTickCount },
    { "KERNEL32.dll", "ExitProcess", (void *)k_ExitProcess },
    { "KERNEL32.dll", "QueryPerformanceCounter", (void *)k_QueryPerformanceCounter },
    { "KERNEL32.dll", "QueryPerformanceFrequency", (void *)k_QueryPerformanceFrequency },
    { "USER32.dll", "WindowFromDC", (void *)u_any4 },
    { "USER32.dll", "GetClientRect", (void *)u_any8 },
    { "USER32.dll", "GetWindowLongA", (void *)u_any8 },
    { "USER32.dll", "SetWindowLongA", (void *)u_any12 },
    { "USER32.dll", "CallWindowProcA", (void *)u_any20 },
    { "USER32.dll", "wsprintfA", (void *)u_wsprintfA },
};

/* ---- the call thunk: u32 call_std(fn, args, n, &popped) ---------------------------------------
 * Pushes args[n-1] .. args[0], calls fn and returns its eax; *popped = the bytes the callee
 * took off the stack (a stdcall function pops exactly its arguments). esp is restored either
 * way, so a wrong pop is measured, not fatal. */
__asm__(".text\n"
        ".globl call_std\n"
        "call_std:\n"
        "  pushl %ebp\n"
        "  movl %esp, %ebp\n"
        "  pushl %ebx\n"
        "  pushl %esi\n"
        "  pushl %edi\n"
        "  movl 12(%ebp), %esi\n"
        "  movl 16(%ebp), %ecx\n"
        "  movl %esp, %edi\n"
        "1:\n"
        "  testl %ecx, %ecx\n"
        "  jz 2f\n"
        "  decl %ecx\n"
        "  pushl (%esi,%ecx,4)\n"
        "  jmp 1b\n"
        "2:\n"
        "  movl %esp, %ebx\n"
        "  cld\n"
        "  call *8(%ebp)\n"
        "  movl %esp, %ecx\n"
        "  subl %ebx, %ecx\n"
        "  movl 20(%ebp), %edx\n"
        "  movl %ecx, (%edx)\n"
        "  movl %edi, %esp\n"
        "  popl %edi\n"
        "  popl %esi\n"
        "  popl %ebx\n"
        "  popl %ebp\n"
        "  ret\n");
extern u32 call_std(void *fn, const u32 *args, u32 n, u32 *popped);

/* ---- the loader ------------------------------------------------------------------------- */
static u32 rd16(const u8 *p)
{
    return (u32)p[0] | (u32)p[1] << 8;
}
static u32 rd32(const u8 *p)
{
    return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}

static u32 image_base, image_size, entry_rva, exp_rva, exp_size;
static u32 relocated, imports_bound;

static void *map(u32 addr, u32 len, u32 flags)
{
    u32 a[6];
    a[0] = addr;
    a[1] = len;
    a[2] = 7;       /* read, write, execute */
    a[3] = flags;
    a[4] = 0xffffffffu;
    a[5] = 0;
    return (void *)sys1(90, (int)a);   /* old_mmap */
}

static void load(void)
{
    const u8 *f = dll_img, *opt, *sec, *dir;
    u32 pe, nsec, optsz, ndir, i, hdrsize, delta;
    if (dll_len < 0x200 || rd16(f) != 0x5a4d)
        fail("no MZ header");
    pe = rd32(f + 0x3c);
    if (rd32(f + pe) != 0x4550)
        fail("no PE signature");
    if (rd16(f + pe + 4) != 0x14c)
        fail("not an i386 image");
    nsec = rd16(f + pe + 6);
    optsz = rd16(f + pe + 20);
    if (!(rd16(f + pe + 22) & 0x2000))
        fail("not a DLL (IMAGE_FILE_DLL clear)");
    opt = f + pe + 24;
    if (rd16(opt) != 0x10b)
        fail("not PE32");
    entry_rva = rd32(opt + 16);
    image_base = rd32(opt + 28);
    image_size = rd32(opt + 56);
    hdrsize = rd32(opt + 60);
    ndir = rd32(opt + 92);
    dir = opt + 96;
    if (ndir < 6)
        fail("fewer than 6 data directories");
    if (force_reloc) {
        /* take the preferred base first, as another DLL would: the image must move */
        void *hold = map(image_base, 0x1000, 0x2u | 0x20u | 0x100000u);
        if ((u32)hold != image_base)
            fail("could not take the preferred base");
    }
    base = map(image_base, image_size, 0x2u | 0x20u | 0x100000u);   /* FIXED_NOREPLACE */
    if ((u32)base != image_base) {
        base = map(0, image_size, 0x2u | 0x20u);
        if ((u32)base >= 0xfffff000u)
            fail("mmap failed");
    }
    memcpy(base, f, hdrsize);
    sec = opt + optsz;
    for (i = 0; i < nsec; i++, sec += 40) {
        u32 vsize = rd32(sec + 8), va = rd32(sec + 12), raw = rd32(sec + 16), ptr = rd32(sec + 20);
        u32 n = raw;
        if (vsize && n > vsize)
            n = vsize;
        if (va + (vsize > n ? vsize : n) > image_size || ptr + n > dll_len)
            fail("a section lies outside the image or the file");
        memcpy(base + va, f + ptr, n);
    }
    /* base relocations (directory 5) when the preferred base was taken */
    delta = (u32)base - image_base;
    if (delta) {
        u32 rva = rd32(dir + 5 * 8), size = rd32(dir + 5 * 8 + 4), off = 0;
        while (off + 8 <= size) {
            const u8 *blk = base + rva + off;
            u32 page = rd32(blk), bsize = rd32(blk + 4), k;
            if (bsize < 8)
                fail("a bad relocation block");
            for (k = 8; k + 2 <= bsize; k += 2) {
                u32 e = rd16(blk + k), type = e >> 12;
                if (type == 3) {
                    u8 *p = base + page + (e & 0xfffu);
                    u32 v = rd32(p) + delta;
                    p[0] = (u8)v, p[1] = (u8)(v >> 8), p[2] = (u8)(v >> 16), p[3] = (u8)(v >> 24);
                } else if (type != 0) {
                    fail("a relocation type other than HIGHLOW");
                }
            }
            off += bsize;
        }
        relocated = 1;
    }
    /* imports (directory 1), by name only */
    {
        u32 rva = rd32(dir + 8);
        const u8 *d = base + rva;
        for (; rva && rd32(d + 12); d += 20) {
            const char *dll = (const char *)(base + rd32(d + 12));
            u32 ilt = rd32(d) ? rd32(d) : rd32(d + 16), iat = rd32(d + 16);
            for (;; ilt += 4, iat += 4) {
                u32 t = rd32(base + ilt), j;
                const char *name;
                void *fn = 0;
                if (!t)
                    break;
                if (t & 0x80000000u)
                    fail("an import by ordinal");
                name = (const char *)(base + t + 2);
                for (j = 0; j < sizeof imports / sizeof imports[0]; j++)
                    if (sieq(dll, imports[j].dll) && seq(name, imports[j].name))
                        fn = imports[j].fn;
                if (!fn) {
                    outs("UNRESOLVED ");
                    outs(dll);
                    outs("!");
                    outs(name);
                    outs("\n");
                    fail("an import the harness does not provide");
                }
                *(void **)(base + iat) = fn;
                imports_bound++;
            }
        }
    }
    exp_rva = rd32(dir);
    exp_size = rd32(dir + 4);
    if (!exp_rva)
        fail("no export table");
}

/* the address of an export, looked up by name as GetProcAddress does */
static void *export_named(const char *name)
{
    const u8 *e = base + exp_rva;
    u32 nnames = rd32(e + 24), fns = rd32(e + 28), names = rd32(e + 32), ords = rd32(e + 36), i;
    for (i = 0; i < nnames; i++)
        if (seq((const char *)(base + rd32(base + names + 4 * i)), name)) {
            u32 rva = rd32(base + fns + 4 * rd16(base + ords + 2 * i));
            if (rva >= exp_rva && rva < exp_rva + exp_size)
                fail("a forwarded export");
            return base + rva;
        }
    return 0;
}

/* ---- the report ----------------------------------------------------------------------------- */
static void report(const char *how, u32 code)
{
    int i;
    outs("LOG-BEGIN\n");
    outb(logbuf, (int)loglen);
    outs("LOG-END\n");
    for (i = 0; i < F_N; i++) {
        outs("FAKE ");
        outs(fname[i]);
        outs(" ");
        outu(ncall[i]);
        outs("\n");
    }
    for (i = 0; i < (int)ncall[F_CF] && i < 8; i++) {
        outs("CREATE ");
        outu(cf_disp[i]);
        outs(" ");
        outs(cf_path[i]);
        outs("\n");
    }
    outs("WRITES-BAD ");
    outu(writes_bad);
    outs("\nHANDLES-OPEN ");
    outu(handles_open);
    outs("\nFILE-LEN ");
    outu(file_len);
    outs("\nEND ");
    outs(how);
    outs(" ");
    outu(code);
    outs("\n");
}

static u32 call_named(const char *name, u32 pop, u32 *eax)
{
    static const u32 zeros[16];
    u32 popped = 0;
    void *fn = export_named(name);
    if (!fn) {
        outs("NOEXPORT ");
        outs(name);
        outs("\n");
        return 0xffffffffu;
    }
    if (pop / 4 > 16)
        fail("a pop over 64 bytes");
    *eax = call_std(fn, zeros, pop / 4, &popped);
    return popped;
}

static void call_line(const char *what, u32 popped, u32 eax)
{
    outs("CALL ");
    outs(what);
    outs(" popped=");
    outu(popped);
    outs(" eax=");
    outx(eax);
    outs("\n");
}

__attribute__((__used__)) int hmain(int argc, char **argv)
{
    const char *sc = argc > 1 ? argv[1] : "all";
    u32 args[3], popped, eax, i, attach_calls;
    int every = 0, again = 0, procexit = 0, early_stub = 0;

    if (seq(sc, "all"))
        every = again = 1;
    else if (seq(sc, "reloc"))
        force_reloc = 1, every = 1;
    else if (seq(sc, "strict"))
        setenv_("MGLX_STRICT", "1"), early_stub = 1;
    else if (seq(sc, "off"))
        setenv_("MGLX_LOG", "off"), early_stub = 1;
    else if (seq(sc, "cap"))
        setenv_("MGLX_LOG_MAX", "4096"), every = 1;
    else if (seq(sc, "append"))
        prefill = 1000, early_stub = 1;
    else if (seq(sc, "restart"))
        prefill = 261000, early_stub = 1;
    else if (seq(sc, "badswitch"))
        setenv_("MGLX_LOG_MAX", "12x"), early_stub = 1;
    else if (seq(sc, "openfail"))
        create_fails = 1, early_stub = 1;
    else if (seq(sc, "procexit"))
        procexit = 1, early_stub = 1;
    else
        fail("unknown scenario");

    load();
    outs("LOADED base=");
    outx((u32)base);
    outs(" preferred=");
    outx(image_base);
    outs(" relocated=");
    outu(relocated);
    outs(" imports=");
    outu(imports_bound);
    outs("\n");

    /* DllMain(hinst, DLL_PROCESS_ATTACH, NULL) at the entry point */
    args[0] = (u32)base;
    args[1] = 1;
    args[2] = 0;
    eax = call_std(base + entry_rva, args, 3, &popped);
    call_line("DllMain(attach)", popped, eax);
    attach_calls = 0;
    for (i = 0; i < F_N; i++)
        attach_calls += ncall[i];
    outs("ATTACH-CALLS ");
    outu(attach_calls);
    outs(" DisableThreadLibraryCalls-arg-is-hinst=");
    outu(dtlc_arg == (u32)base);
    outs("\n");

    eax = call_std(export_named("DllInitialize"), args, 3, &popped);
    call_line("DllInitialize", popped, eax);

    if (early_stub) {
        popped = call_named("glBegin", 4, &eax);
        call_line("glBegin", popped, eax);
    }
    if (every)
        for (i = 0; i < ncalls; i++) {
            if (seq(calls[i].name, "DllInitialize"))
                continue;
            popped = call_named(calls[i].name, calls[i].pop, &eax);
            call_line(calls[i].name, popped, eax);
        }
    if (again) {
        popped = call_named("glBegin", 4, &eax);
        call_line("glBegin", popped, eax);
        popped = call_named("glVertex3f", 12, &eax);
        call_line("glVertex3f", popped, eax);
        popped = call_named("glVertex3f", 12, &eax);
        call_line("glVertex3f", popped, eax);
    }

    /* DllMain(hinst, DLL_PROCESS_DETACH, lpReserved): NULL = FreeLibrary */
    args[1] = 0;
    args[2] = procexit ? 1u : 0u;
    eax = call_std(base + entry_rva, args, 3, &popped);
    call_line(procexit ? "DllMain(process exit)" : "DllMain(detach)", popped, eax);
    report("return", 0);
    flush_out();
    return 0;
}

__asm__(".text\n"
        ".globl _start\n"
        "_start:\n"
        "  movl (%esp), %eax\n"
        "  leal 4(%esp), %edx\n"
        "  andl $-16, %esp\n"
        "  subl $8, %esp\n"
        "  pushl %edx\n"
        "  pushl %eax\n"
        "  call hmain\n"
        "  movl %eax, %ebx\n"
        "  movl $1, %eax\n"
        "  int $0x80\n");
