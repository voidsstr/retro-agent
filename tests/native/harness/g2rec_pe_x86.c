/* SPDX-License-Identifier: MIT */
/* g2rec_pe_x86.c - runs a recorder DLL of voodoo-cleanroom/voodoo2/tools/ (g2rec's glide2x.dll
 * in proxy or fake mode, or mglspy.dll) on the Linux host, 32-bit and freestanding. Built and run
 * by tests/python/test_g2rec.py and test_mglspy.py (through recorder_support.py), which write
 * g2rec_case.h next to it first.
 *
 * It does what Windows' loader does and nothing more: maps the PE image (at its preferred base,
 * else anywhere with the base relocations applied), binds every import BY NAME - KERNEL32 and
 * USER32 to the fakes below, G2NEXT.DLL to generated "next" thunks - and calls the entry point.
 * mglspy reaches its next DLL through the fake LoadLibraryA and GetProcAddress, which hand out
 * the same thunks. Then it plays a scenario's call script, calling each export by name (or the
 * pointer the previous call returned) through call_chk, which:
 *   - loads the x87 control word the script asks for, and fills ebx, esi, edi and ebp with
 *     marker values;
 *   - measures the bytes the callee popped, and reads back eax, edx, the four registers, the
 *     control word and the x87 stack top (and pops a float a callee returned in st(0)).
 * Every next thunk prints the arguments it received, the control word and the x87 stack top it
 * saw, and returns marker values in eax and edx. The fake WriteFile collects the log (and the
 * .bin dump); the report on stdout is what the tests check. A missing import, an import by
 * ordinal or a forwarded export stops it (exit code 2); a crash is a signal the test reports.
 *
 * g2rec_case.h (generated) holds the DLL (dll_img, dll_len, DLL_FILE), the data pool (mapped at
 * POOL_BASE, filled by a formula, then pool_patch[]), the next thunks (nexts[], nx_fn[]), the
 * Win32 environment block (env_block) and the scenarios (scens[]).
 *
 * Compile: gcc -m32 -std=gnu11 -O1 -ffreestanding -fno-builtin -fno-pie -fno-stack-protector
 * -fno-asynchronous-unwind-tables -fno-tree-loop-distribute-patterns -mno-sse -c; link: ld -m
 * elf_i386 -static -nostdlib -e _start. Linux i386 system calls only (int $0x80), no libc.
 */
#include <stdarg.h>

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define WINAPI __attribute__((__stdcall__))

/* the call script (g2rec_case.h fills these in) */
#define CL_VIA_EAX 1u      /* call the pointer the previous call returned, not an export */
#define CL_FRET 2u         /* the callee returns a float in st(0) */
#define CL_FILL_LFB 4u     /* after the call: fill the LFB the lock described (a[5] -> info) */
struct cl {
    const char *name;
    u16 pop;
    u8 flags;
    u32 cw, tid;
    u32 a[16];
};
struct sc {
    const char *name;
    const char *const *env;        /* "NAME=VALUE", NULL-terminated */
    u32 prefill;                   /* bytes the log file holds before this load */
    u32 create_fails, crt, loadlib;  /* create_fails: bit i fails the i-th CreateFileA (error 3);
                                        loadlib: 0 loads, 1 fails (126), 2 returns the DLL itself */
    u32 reloc;                     /* take the preferred base first: the image must be relocated */
    const char *missing;           /* GetProcAddress on the next DLL refuses this name */
    const struct cl *calls;
    u32 ncalls;
};
struct nx {
    const char *name;
    u16 pop;
    u8 fret;                       /* bit 0: answers in st(0); bit 1: an extension, which only
                                      the next's wglGetProcAddress hands out */
};

#include "g2rec_case.h"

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

static char obuf[1 << 16];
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
static void outxn(u32 v, int digits)
{
    static const char h[] = "0123456789abcdef";
    int i;
    for (i = (digits - 1) * 4; i >= 0; i -= 4)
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

/* ---- the scenario ---------------------------------------------------------------------------- */
static const struct sc *S;
static char envn[24][64], envv[24][300];
static int nenv;
static u32 cur_tid = 0x77;
static u8 *base;

static void env_set(const char *n, const char *v)
{
    int i, k;
    for (i = 0; i < nenv; i++)
        if (sieq(envn[i], n))
            break;
    if (i == nenv) {
        if (nenv == 24)
            fail("too many environment variables");
        nenv++;
    }
    for (k = 0; n[k] && k < 63; k++)
        envn[i][k] = n[k];
    envn[i][k] = 0;
    for (k = 0; v[k] && k < 299; k++)
        envv[i][k] = v[k];
    envv[i][k] = 0;
}

/* ---- the fake KERNEL32 and USER32 ------------------------------------------------------------ */
enum {
    F_DTLC, F_GETENV, F_SETENV, F_GES, F_FES, F_GMFN, F_GMH, F_GPA, F_LL, F_FL, F_GLE, F_CF,
    F_SFP, F_WF, F_CH, F_GTC, F_QPC, F_QPF, F_PID, F_TID, F_VA, F_VF, F_WSP, F_N
};
static const char *const fname[F_N] = {
    "DisableThreadLibraryCalls", "GetEnvironmentVariableA", "SetEnvironmentVariableA",
    "GetEnvironmentStrings", "FreeEnvironmentStringsA", "GetModuleFileNameA", "GetModuleHandleA",
    "GetProcAddress", "LoadLibraryA", "FreeLibrary", "GetLastError", "CreateFileA",
    "SetFilePointer", "WriteFile", "CloseHandle", "GetTickCount", "QueryPerformanceCounter",
    "QueryPerformanceFrequency", "GetCurrentProcessId", "GetCurrentThreadId", "VirtualAlloc",
    "VirtualFree", "wsprintfA"
};
static u32 ncall[F_N];
static u32 dtlc_arg;
static char logbuf[1 << 20];
static u32 loglen, log_file_len;
static u8 binbuf[1 << 18];
static u32 binlen;
static u32 writes_bad, handles_open;
static char cf_path[8][300];
static u32 cf_disp[8], cf_kind[8];
static u32 tick = 1000, qpc_lo = 5000;
static char ll_path[300];
static u32 last_error;
#define H_NEXT 0x4e580000u
#define H_CRT 0x4d560000u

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
        if (sieq(name, envn[i])) {
            u32 len = (u32)slen(envv[i]);
            if (len >= size)
                return len + 1;   /* the size it needs, terminator included */
            memcpy(buf, envv[i], len + 1);
            return len;
        }
    if (size)
        buf[0] = 0;
    return 0;
}
static u32 WINAPI k_SetEnvironmentVariableA(const char *name, const char *value)
{
    ncall[F_SETENV]++;
    outs("SETENV ");
    outs(name);
    outs("=");
    outs(value ? value : "(delete)");
    outs("\n");
    if (value)
        env_set(name, value);
    return 1;
}
static char *WINAPI k_GetEnvironmentStrings(void)
{
    ncall[F_GES]++;
    return (char *)env_block;
}
static u32 WINAPI k_FreeEnvironmentStringsA(char *p)
{
    ncall[F_FES]++;
    if (p != env_block)
        fail("FreeEnvironmentStringsA got a block GetEnvironmentStrings did not hand out");
    return 1;
}
static void copy_name(char *buf, u32 size, const char *p, u32 *out)
{
    u32 n = (u32)slen(p);
    if (!size) {
        *out = 0;
        return;
    }
    if (n >= size)
        n = size - 1;
    memcpy(buf, p, n);
    buf[n] = 0;
    *out = n;
}
static u32 WINAPI k_GetModuleFileNameA(u32 h, char *buf, u32 size)
{
    u32 n;
    ncall[F_GMFN]++;
    copy_name(buf, size, h == 0 ? "C:\\GAMES\\QUAKE2\\quake2.exe"
                         : h == (u32)base ? "C:\\GAMES\\QUAKE2\\" DLL_FILE
                         : h == H_NEXT ? "C:\\GAMES\\QUAKE2\\G2NEXT.DLL"
                         : h == H_CRT ? "C:\\WINDOWS\\SYSTEM\\MSVCRT.DLL" : "", &n);
    return n;
}
static u32 WINAPI k_GetModuleHandleA(const char *n)
{
    ncall[F_GMH]++;
    if (n && sieq(n, "G2NEXT.DLL"))
        return H_NEXT;
    if (n && S->crt && sieq(n, "msvcrt.dll"))
        return H_CRT;
    return 0;
}

/* a loaded msvcrt's environment (scenario crt): its own copy, which _putenv changes */
static char *crt_env[] = { "SST_DUALHEAD=0", "COMSPEC=C:\\COMMAND.COM", "FX_GLIDE_SWAPINTERVAL=1", 0 };
static char **crt_environ = crt_env;
static char ***__attribute__((cdecl)) crt_p_environ(void)
{
    return &crt_environ;
}
static char *__attribute__((cdecl)) crt_getenv(const char *n)
{
    int i, k;
    for (i = 0; crt_env[i]; i++) {
        for (k = 0; n[k] && crt_env[i][k] == n[k]; k++)
            ;
        if (!n[k] && crt_env[i][k] == '=')
            return crt_env[i] + k + 1;
    }
    return 0;
}

static u32 next_lookup(const char *name)
{
    u32 i;
    for (i = 0; i < sizeof nexts / sizeof nexts[0]; i++)
        if (seq(nexts[i].name, name))
            return i;
    return 0xffffffffu;
}
static void *WINAPI k_GetProcAddress(u32 h, const char *n)
{
    u32 k;
    ncall[F_GPA]++;
    if ((u32)n < 0x10000u)
        fail("GetProcAddress by ordinal");
    if (h == H_CRT) {
        if (seq(n, "__p__environ"))
            return (void *)crt_p_environ;
        if (seq(n, "_environ"))
            return (void *)&crt_environ;
        if (seq(n, "getenv"))
            return (void *)crt_getenv;
        return 0;
    }
    if (h != H_NEXT)
        return 0;
    if (S->missing && seq(n, S->missing))
        return 0;
    k = next_lookup(n);
    if (k != 0xffffffffu && (nexts[k].fret & 2u))
        return 0;           /* an extension: a MiniGL hands it out through wglGetProcAddress only */
    return k == 0xffffffffu ? 0 : nx_fn[k];
}
static u32 WINAPI k_LoadLibraryA(const char *p)
{
    u32 n;
    ncall[F_LL]++;
    copy_name(ll_path, sizeof ll_path, p, &n);
    outs("LOADLIBRARY ");
    outs(p);
    outs("\n");
    if (S->loadlib == 1) {
        last_error = 126;
        return 0;
    }
    if (S->loadlib == 2)
        return (u32)base;
    return H_NEXT;
}
static u32 WINAPI k_FreeLibrary(u32 h)
{
    ncall[F_FL]++;
    outs("FREELIBRARY ");
    outxn(h, 8);
    outs("\n");
    return 1;
}
static u32 WINAPI k_GetLastError(void)
{
    ncall[F_GLE]++;
    return last_error;
}
static u32 WINAPI k_CreateFileA(const char *path, u32 access, u32 share, void *sa, u32 disp,
                                u32 flags, u32 tmpl)
{
    u32 i = ncall[F_CF]++, n;
    int l = slen(path);
    (void)access, (void)share, (void)sa, (void)flags, (void)tmpl;
    if (i < 8) {
        copy_name(cf_path[i], sizeof cf_path[i], path, &n);
        cf_disp[i] = disp;
        cf_kind[i] = l > 4 && sieq(path + l - 4, ".bin");
    }
    if (i < 32 && (S->create_fails >> i) & 1) {     /* bit i: the i-th create fails */
        last_error = 3;                                 /* ERROR_PATH_NOT_FOUND */
        return 0xffffffffu;
    }
    if (!(l > 4 && sieq(path + l - 4, ".bin"))) {
        if (disp == 2)          /* CREATE_ALWAYS */
            log_file_len = 0;
        else
            log_file_len = S->prefill;
    }
    handles_open++;
    return (l > 4 && sieq(path + l - 4, ".bin")) ? 0x7800 + i : 0x7700 + i;
}
static u32 WINAPI k_SetFilePointer(u32 h, int dist, int *high, u32 method)
{
    ncall[F_SFP]++;
    (void)high;
    if (method == 2 && dist == 0)   /* FILE_END */
        return (h & 0xff00u) == 0x7800u ? 0 : log_file_len;
    return 0xffffffffu;
}
static u32 WINAPI k_WriteFile(u32 h, const char *buf, u32 n, u32 *written, void *ov)
{
    u32 i;
    (void)ov;
    ncall[F_WF]++;
    if ((h & 0xff00u) == 0x7800u) {
        for (i = 0; i < n && binlen < sizeof binbuf; i++)
            binbuf[binlen++] = (u8)buf[i];
    } else {
        if (n < 2 || buf[n - 2] != '\r' || buf[n - 1] != '\n')
            writes_bad++;   /* the recorder writes whole lines only */
        for (i = 0; i < n && loglen < sizeof logbuf; i++)
            logbuf[loglen++] = buf[i];
        log_file_len += n;
    }
    if (written)
        *written = n;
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
static u32 WINAPI k_GetTickCount(void)
{
    ncall[F_GTC]++;
    return tick += 16;
}
static u32 WINAPI k_QueryPerformanceCounter(u32 *v)
{
    ncall[F_QPC]++;
    if (v)
        v[0] = qpc_lo += 1000, v[1] = 1;      /* a high dword, so both halves are logged */
    return 1;
}
static u32 WINAPI k_QueryPerformanceFrequency(u32 *v)
{
    ncall[F_QPF]++;
    if (v)
        v[0] = 0x00123456u, v[1] = 0;
    return 1;
}
static u32 WINAPI k_GetCurrentProcessId(void)
{
    ncall[F_PID]++;
    return 0x1234;
}
static u32 WINAPI k_GetCurrentThreadId(void)
{
    ncall[F_TID]++;
    return cur_tid;
}
static void *WINAPI k_VirtualAlloc(void *addr, u32 size, u32 type, u32 prot)
{
    void *p;
    ncall[F_VA]++;
    (void)type, (void)prot;
    if (addr)
        fail("VirtualAlloc at an address");
    p = map(0, (size + 4095u) & ~4095u, 0x2u | 0x20u);
    return (u32)p >= 0xfffff000u ? 0 : p;
}
static u32 WINAPI k_VirtualFree(void *p, u32 size, u32 type)
{
    (void)p, (void)size, (void)type;
    ncall[F_VF]++;
    return 1;
}

/* wsprintfA: cdecl, the conversions the recorders use (%s %c %u %d %i %x %X, a '0' flag and a
   width; %% ) */
static int u_wsprintfA(char *buf, const char *fmt, ...)
{
    va_list ap;
    int n = 0;
    ncall[F_WSP]++;
    va_start(ap, fmt);
    while (*fmt) {
        char pad = ' ', t[16];
        int w = 0, k = 0, neg = 0;
        u32 v;
        if (*fmt != '%') {
            buf[n++] = *fmt++;
            continue;
        }
        fmt++;
        if (*fmt == '%') {
            buf[n++] = '%';
            fmt++;
            continue;
        }
        if (*fmt == '0')
            pad = '0', fmt++;
        while (*fmt >= '0' && *fmt <= '9')
            w = w * 10 + (*fmt++ - '0');
        if (*fmt == 'l')
            fmt++;
        switch (*fmt++) {
        case 's': {
            const char *s = va_arg(ap, const char *);
            while (s && *s)
                buf[n++] = *s++;
            continue;
        }
        case 'c':
            buf[n++] = (char)va_arg(ap, int);
            continue;
        case 'u':
            v = va_arg(ap, u32);
            do
                t[k++] = (char)('0' + v % 10);
            while (v /= 10);
            break;
        case 'd': case 'i': {
            int x = va_arg(ap, int);
            v = x < 0 ? 0u - (u32)x : (u32)x;
            neg = x < 0;
            do
                t[k++] = (char)('0' + v % 10);
            while (v /= 10);
            break;
        }
        case 'x': case 'X':
            v = va_arg(ap, u32);
            do
                t[k++] = "0123456789abcdef"[v & 15];
            while (v >>= 4);
            break;
        default:
            fail("wsprintfA: a conversion the harness does not know");
        }
        if (neg)
            w--;
        if (neg && pad == '0')
            buf[n++] = '-';
        while (w-- > k)
            buf[n++] = pad;
        if (neg && pad != '0')
            buf[n++] = '-';
        while (k)
            buf[n++] = t[--k];
    }
    va_end(ap);
    buf[n] = 0;
    return n;
}

static const struct {
    const char *dll, *name;
    void *fn;
} imports[] = {
    { "KERNEL32.dll", "DisableThreadLibraryCalls", (void *)k_DisableThreadLibraryCalls },
    { "KERNEL32.dll", "GetEnvironmentVariableA", (void *)k_GetEnvironmentVariableA },
    { "KERNEL32.dll", "SetEnvironmentVariableA", (void *)k_SetEnvironmentVariableA },
    { "KERNEL32.dll", "GetEnvironmentStrings", (void *)k_GetEnvironmentStrings },
    { "KERNEL32.dll", "FreeEnvironmentStringsA", (void *)k_FreeEnvironmentStringsA },
    { "KERNEL32.dll", "GetModuleFileNameA", (void *)k_GetModuleFileNameA },
    { "KERNEL32.dll", "GetModuleHandleA", (void *)k_GetModuleHandleA },
    { "KERNEL32.dll", "GetProcAddress", (void *)k_GetProcAddress },
    { "KERNEL32.dll", "LoadLibraryA", (void *)k_LoadLibraryA },
    { "KERNEL32.dll", "FreeLibrary", (void *)k_FreeLibrary },
    { "KERNEL32.dll", "GetLastError", (void *)k_GetLastError },
    { "KERNEL32.dll", "CreateFileA", (void *)k_CreateFileA },
    { "KERNEL32.dll", "SetFilePointer", (void *)k_SetFilePointer },
    { "KERNEL32.dll", "WriteFile", (void *)k_WriteFile },
    { "KERNEL32.dll", "CloseHandle", (void *)k_CloseHandle },
    { "KERNEL32.dll", "GetTickCount", (void *)k_GetTickCount },
    { "KERNEL32.dll", "QueryPerformanceCounter", (void *)k_QueryPerformanceCounter },
    { "KERNEL32.dll", "QueryPerformanceFrequency", (void *)k_QueryPerformanceFrequency },
    { "KERNEL32.dll", "GetCurrentProcessId", (void *)k_GetCurrentProcessId },
    { "KERNEL32.dll", "GetCurrentThreadId", (void *)k_GetCurrentThreadId },
    { "KERNEL32.dll", "VirtualAlloc", (void *)k_VirtualAlloc },
    { "KERNEL32.dll", "VirtualFree", (void *)k_VirtualFree },
    { "USER32.dll", "wsprintfA", (void *)u_wsprintfA },
};

/* ---- the next DLL: every thunk (g2rec_case.h) lands here --------------------------------- */
__attribute__((used)) u32 nx_edx;
__attribute__((used)) u32 nx_record(u32 idx, const u32 *args, u32 cw)
{
    u16 sw;
    u32 i, n = nexts[idx].pop / 4;
    __asm__ volatile("fnstsw %0" : "=m"(sw));
    outs("NEXT ");
    outs(nexts[idx].name);
    outs(" cw=");
    outxn(cw & 0xffffu, 4);
    outs(" top=");
    outu((sw >> 11) & 7u);
    outs(" args=");
    for (i = 0; i < n; i++) {
        if (i)
            outs(",");
        outxn(args[i], 8);
    }
    outs("\n");
    nx_edx = 0xed000000u | idx;
    if (seq(nexts[idx].name, "wglGetProcAddress")) {
        /* an extension the next DLL "has": its thunk; anything else: NULL */
        u32 k = args[0] ? next_lookup((const char *)args[0]) : 0xffffffffu;
        return k == 0xffffffffu ? 0 : (u32)nx_fn[k];
    }
    return 0xa0000011u | (idx << 8);
}

/* ---- the call thunk ----------------------------------------------------------------------- *
 * call_chk(fn, args, n, cw, fret): loads cw, pushes args[n-1] .. args[0], fills ebx esi edi ebp
 * with markers and calls fn; then records eax, edx, the four registers, esp, the control word
 * and the x87 status (TOP) before the float (if any) is popped and after. */
__attribute__((used)) u32 chk_saved_ebp, chk_saved_esp, chk_esp_before, chk_esp_after;
__attribute__((used)) u32 chk_eax, chk_edx, chk_ebx, chk_esi, chk_edi, chk_ebp, chk_fret;
__attribute__((used)) u16 chk_cw_after, chk_sw_before, chk_sw_after, chk_sw_final;
__asm__(".text\n"
        ".globl call_chk\n"
        "call_chk:\n"
        "  pushl %ebp\n"
        "  movl %esp, %ebp\n"
        "  pushl %ebx\n"
        "  pushl %esi\n"
        "  pushl %edi\n"
        "  movl %ebp, chk_saved_ebp\n"
        "  movl %esp, chk_saved_esp\n"
        "  fldcw 20(%ebp)\n"
        "  fnstsw chk_sw_before\n"
        "  movl 12(%ebp), %esi\n"
        "  movl 16(%ebp), %ecx\n"
        "1:\n"
        "  testl %ecx, %ecx\n"
        "  jz 2f\n"
        "  decl %ecx\n"
        "  pushl (%esi,%ecx,4)\n"
        "  jmp 1b\n"
        "2:\n"
        "  movl %esp, chk_esp_before\n"
        "  movl 8(%ebp), %eax\n"
        "  movl $0xb0b0b0b0, %ebx\n"
        "  movl $0x51515151, %esi\n"
        "  movl $0xd1d1d1d1, %edi\n"
        "  movl $0xebebebeb, %ebp\n"
        "  cld\n"
        "  call *%eax\n"
        "  movl %esp, chk_esp_after\n"
        "  movl %eax, chk_eax\n"
        "  movl %edx, chk_edx\n"
        "  movl %ebx, chk_ebx\n"
        "  movl %esi, chk_esi\n"
        "  movl %edi, chk_edi\n"
        "  movl %ebp, chk_ebp\n"
        "  fnstcw chk_cw_after\n"
        "  fnstsw chk_sw_after\n"
        "  movl chk_saved_ebp, %ebp\n"
        "  testl $1, 24(%ebp)\n"
        "  jz 3f\n"
        "  fstps chk_fret\n"
        "3:\n"
        "  fnstsw chk_sw_final\n"
        "  movl chk_saved_esp, %esp\n"
        "  popl %edi\n"
        "  popl %esi\n"
        "  popl %ebx\n"
        "  popl %ebp\n"
        "  ret\n");
extern void call_chk(void *fn, const u32 *args, u32 n, u32 cw, u32 fret);

/* ---- the loader ------------------------------------------------------------------------- */
static u32 rd16(const u8 *p)
{
    return (u32)p[0] | (u32)p[1] << 8;
}
static u32 rd32(const u8 *p)
{
    return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}

static u32 image_base, image_size, entry_rva, exp_rva, exp_size, relocated, imports_bound;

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
    if (S->reloc) {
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
    {
        u32 rva = rd32(dir + 8);
        const u8 *d = base + rva;
        for (; rva && rd32(d + 12); d += 20) {
            const char *dll = (const char *)(base + rd32(d + 12));
            u32 ilt = rd32(d) ? rd32(d) : rd32(d + 16), iat = rd32(d + 16);
            int next = sieq(dll, "G2NEXT.DLL");
            for (;; ilt += 4, iat += 4) {
                u32 t = rd32(base + ilt), j;
                const char *name;
                void *fn = 0;
                if (!t)
                    break;
                if (t & 0x80000000u)
                    fail("an import by ordinal");
                name = (const char *)(base + t + 2);
                if (next) {
                    j = next_lookup(name);
                    if (j != 0xffffffffu)
                        fn = nx_fn[j];
                } else {
                    for (j = 0; j < sizeof imports / sizeof imports[0]; j++)
                        if (sieq(dll, imports[j].dll) && seq(name, imports[j].name))
                            fn = imports[j].fn;
                }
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
static void report(void)
{
    u32 i;
    outs("LOG-BEGIN\n");
    outb(logbuf, (int)loglen);
    outs("LOG-END\n");
    outs("BIN ");
    for (i = 0; i < binlen; i++)
        outxn(binbuf[i], 2);
    outs("\n");
    for (i = 0; i < F_N; i++) {
        outs("FAKE ");
        outs(fname[i]);
        outs(" ");
        outu(ncall[i]);
        outs("\n");
    }
    for (i = 0; i < ncall[F_CF] && i < 8; i++) {
        outs("CREATE ");
        outu(cf_disp[i]);
        outs(cf_kind[i] ? " bin " : " log ");
        outs(cf_path[i]);
        outs("\n");
    }
    outs("WRITES-BAD ");
    outu(writes_bad);
    outs("\nHANDLES-OPEN ");
    outu(handles_open);
    outs("\nFILE-LEN ");
    outu(log_file_len);
    outs("\nEND\n");
}

static void call_line(const char *what, const struct cl *c)
{
    outs("CALL ");
    outs(what);
    outs(" popped=");
    outu(chk_esp_after - chk_esp_before);
    outs(" eax=");
    outxn(chk_eax, 8);
    outs(" edx=");
    outxn(chk_edx, 8);
    outs(" regs=");
    outs(chk_ebx == 0xb0b0b0b0u && chk_esi == 0x51515151u && chk_edi == 0xd1d1d1d1u &&
         chk_ebp == 0xebebebebu ? "ok" : "CLOBBERED");
    outs(" cw=");
    outxn(chk_cw_after, 4);
    outs(" top=");
    outu((chk_sw_before >> 11) & 7u);
    outs("/");
    outu((chk_sw_after >> 11) & 7u);
    outs("/");
    outu((chk_sw_final >> 11) & 7u);
    if (c && (c->flags & CL_FRET)) {
        outs(" fret=");
        outxn(chk_fret, 8);
    }
    outs("\n");
    flush_out();
}

/* the LFB a lock described: fill it as a game would, 16-bit pixels (x + 7y) */
static void fill_lfb(const u32 *info, u32 w, u32 h)
{
    u8 *p = (u8 *)info[1];
    u32 stride = info[2], x, y;
    if (!p)
        return;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++) {
            u32 v = x + 7 * y;
            p[y * stride + 2 * x] = (u8)v;
            p[y * stride + 2 * x + 1] = (u8)(v >> 8);
        }
}

__attribute__((__used__)) int hmain(int argc, char **argv)
{
    const char *want = argc > 1 ? argv[1] : "";
    u32 args[3], i, prev_eax = 0;
    u8 *pool;
    for (i = 0; i < sizeof scens / sizeof scens[0]; i++)
        if (seq(scens[i].name, want))
            S = &scens[i];
    if (!S)
        fail("unknown scenario");
    for (i = 0; S->env[i]; i++) {
        char n[64];
        const char *kv = S->env[i];
        int k = 0;
        while (kv[k] && kv[k] != '=' && k < 63)
            n[k] = kv[k], k++;
        n[k] = 0;
        env_set(n, kv[k] == '=' ? kv + k + 1 : "");
    }
    pool = map(POOL_BASE, POOL_SIZE, 0x2u | 0x20u | 0x100000u);
    if ((u32)pool != POOL_BASE)
        fail("could not map the data pool at its address");
    for (i = 0; i < POOL_SIZE; i++)
        pool[i] = (u8)(i * 131u + (i >> 8) * 7u + 3u);
    for (i = 0; i < sizeof pool_patch / sizeof pool_patch[0]; i++)
        memcpy(pool + pool_patch[i].off, pool_patch[i].bytes, pool_patch[i].len);

    load();
    outs("LOADED base=");
    outxn((u32)base, 8);
    outs(" preferred=");
    outxn(image_base, 8);
    outs(" relocated=");
    outu(relocated);
    outs(" imports=");
    outu(imports_bound);
    outs("\n");

    args[0] = (u32)base;
    args[1] = 1;
    args[2] = 0;
    call_chk(base + entry_rva, args, 3, 0x037f, 0);
    call_line("DllMain(attach)", 0);
    outs("ATTACH dtlc_is_hinst=");
    outu(dtlc_arg == (u32)base);
    outs(" create=");
    outu(ncall[F_CF]);
    outs(" loadlibrary=");
    outu(ncall[F_LL]);
    outs("\n");

    for (i = 0; i < S->ncalls; i++) {
        const struct cl *c = &S->calls[i];
        void *fn = (c->flags & CL_VIA_EAX) ? (void *)prev_eax : export_named(c->name);
        if (!fn) {
            outs("NOEXPORT ");
            outs(c->name);
            outs("\n");
            continue;
        }
        cur_tid = c->tid;
        call_chk(fn, c->a, c->pop / 4u, c->cw, (c->flags & CL_FRET) ? 1u : 0u);
        prev_eax = chk_eax;
        call_line(c->name, c);
        if (c->flags & CL_FILL_LFB)
            fill_lfb((const u32 *)c->a[5], 640, 480);
    }

    args[1] = 0;
    args[2] = 0;
    call_chk(base + entry_rva, args, 3, 0x037f, 0);
    call_line("DllMain(detach)", 0);
    report();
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
