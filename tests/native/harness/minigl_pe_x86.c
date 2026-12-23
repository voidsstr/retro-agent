/* SPDX-License-Identifier: MIT */
/* minigl_pe_x86.c - runs mglx.dll (voodoo-cleanroom/minigl), a SKELETON build or a normal
 * one, on the Linux host, 32-bit and freestanding. Built and run by
 * tests/python/test_minigl_build.py, which writes mglx_dll.h next to it first.
 *
 * It does what Windows' loader does for this DLL and nothing more: maps the PE image (at its
 * preferred base, else anywhere with the base relocations applied), binds every import BY
 * NAME to the fake KERNEL32, USER32 and glide2x functions below, and calls the entry point.
 * Then it calls DllInitialize and the exports by name through the export table, through a
 * thunk that measures how many bytes each callee pops, and calls DllMain's detach. The fake
 * WriteFile collects the log; the report on stdout is what the test checks. An import the
 * fakes do not provide, an import by ordinal or a forwarded export stops it (exit code 2).
 *
 * mglx_dll.h (generated) holds the DLL's bytes (dll_img, dll_len), the call table (calls[],
 * ncalls: each export's name and its stack pop from exports.txt) and MGL_GLIDE_DEF, the
 * glide2x functions of minigl/glide2x.def with their stack pops. mgl_transport.h (minigl/src,
 * on the include path) gives the transport's layout and the packet 3 fields: the harness
 * plays Glide's side of it with its own memory FIFO (WP8, plan section 9.1).
 *
 * argv[1] picks the scenario. A SKELETON build:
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
 * A normal build (fake Glide 2 board, a 640x480 window, a context, the scenes below, the
 * context deleted, detach):
 *   stepc      glide2x.dll exports the transport: step C writes the scenes' packets into the
 *              harness's FIFO (128 words, so makeRoom wraps it), flags = V2TC
 *   stepc24    as stepc, called at PC24 (Quake II's x87 control word) instead of Linux's PC64
 *   stepcv     as stepc with MGLX_VALIDATE=1
 *   stepcasm   as stepc with MGLX_EMIT=asm (the scenes' layout, X Y ARGB Z Wb, is not one
 *              emit_x87.S's bodies handle: the C body writes every packet)
 *   stepcnov2tc  as stepc with the transport's flags 0 (forget() must not be called)
 *   stepcroom  as stepc, but the first makeRoom that needs the FIFO to wrap leaves it full:
 *              step C must stop there and step B draw the rest of that batch
 *   stepcserial  as stepc, but the first makeRoom that wraps the FIFO also moves Glide's
 *              state serial: no packet may follow until mglx has validated again
 *   stepb      MGLX_TRANSPORT=0: step B
 *   stepbnoexp glide2x.dll has no transport export
 *   stepbnull  the export returns NULL
 *   stepbabi   the transport says ABI 2
 * Every glide2x entry and transport call checks that no word past *fifoPtr was written (no
 * packet open while Glide runs) and that *fifoRoom matches *fifoPtr; every draw call checks
 * that forget() followed the last packet (V2TC); every GL call checks its stack pop, that the
 * x87 control word comes back unchanged and that the x87 stack is empty.
 *
 * Compile: gcc -m32 -std=gnu11 -O1 -ffreestanding -fno-builtin -fno-pie -fno-stack-protector
 * -fno-asynchronous-unwind-tables -fno-tree-loop-distribute-patterns -mno-sse -c; link: ld -m
 * elf_i386 -static -nostdlib -e _start. Linux i386 system calls only (int $0x80), no libc.
 */
#include "mglx_dll.h"
#include "mgl_transport.h"      /* FxV2XTransport, GrVertex, GrHwConfiguration, MGL_PKT3_* */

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
static void outh(u32 v)     /* 8 hex digits, no prefix */
{
    static const char h[] = "0123456789abcdef";
    int i;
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
static int glide_mode;      /* a normal build: a board, a window and a context */
static int x_export = 1;    /* glide2x.dll exports MGL_TRANSPORT_EXPORT */
static int x_null;          /* ... and it returns NULL */
static u32 x_abi = FXV2X_ABI;
static u32 x_flags = FXV2X_FLAG_V2TC;
static int cw24;            /* call the DLL at PC24 */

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
/* the names asked for, for the report */
#define GLIDE_MODULE 0x6E000000u
static char gmh_name[8][64], gpa_name[8][64];
static void keep_name(char dst[64], const char *n)
{
    int i = 0;
    if ((u32)n < 0x10000u) {            /* NULL, or an ordinal */
        dst[0] = '#';
        dst[1] = 0;
        return;
    }
    for (; n[i] && i < 63; i++)
        dst[i] = n[i];
    dst[i] = 0;
}
static u32 x_get_addr(void);
static u32 WINAPI k_GetModuleHandleA(const char *n)
{
    u32 i = ncall[F_GMH]++;
    if (i < 8)
        keep_name(gmh_name[i], n);
    if (glide_mode && (u32)n >= 0x10000u && sieq(n, "glide2x.dll"))
        return GLIDE_MODULE;
    return 0;
}
static u32 WINAPI k_GetProcAddress(u32 h, const char *n)
{
    u32 i = ncall[F_GPA]++;
    if (i < 8)
        keep_name(gpa_name[i], n);
    if (h == GLIDE_MODULE && x_export && (u32)n >= 0x10000u && seq(n, MGL_TRANSPORT_EXPORT))
        return x_get_addr();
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
#define FAKE_HDC   0x00000DC0u
#define FAKE_HWND  0x0000A000u
static u32 wndproc = 0x00005150u;     /* the game's window procedure */
static u32 WINAPI u_WindowFromDC(u32 hdc)
{
    ncall[F_USER]++;
    return glide_mode && hdc == FAKE_HDC ? FAKE_HWND : 0;
}
static u32 WINAPI u_GetClientRect(u32 hwnd, int *rc)
{
    ncall[F_USER]++;
    if (!glide_mode || hwnd != FAKE_HWND || !rc)
        return 0;
    rc[0] = rc[1] = 0;
    rc[2] = 640;
    rc[3] = 480;
    return 1;
}
static u32 WINAPI u_GetWindowLongA(u32 hwnd, int idx)
{
    ncall[F_USER]++;
    return glide_mode && hwnd == FAKE_HWND && idx == -4 ? wndproc : 0;   /* GWL_WNDPROC */
}
static u32 WINAPI u_SetWindowLongA(u32 hwnd, int idx, u32 v)
{
    u32 old = wndproc;
    ncall[F_USER]++;
    if (!glide_mode || hwnd != FAKE_HWND || idx != -4)
        return 0;
    wndproc = v;
    return old;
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

/* ---- the fake glide2x: one Voodoo 2 and Glide's side of the transport (plan 9.1) ----------
 * Every function of minigl/glide2x.def (MGL_GLIDE_DEF, generated from it) has a counting fake
 * popping its bytes; the ones whose results mglx reads, and the draw calls, have their own.
 *
 * The transport hands out a memory FIFO of XF_WORDS dwords filled with XF_FILL, with
 * XF_GUARD more words past its end that nothing may write. makeRoom wraps it like Glide's:
 * the words of the lap so far go to the stream xs[] (every committed word, in order), the
 * FIFO is filled again and *fifoPtr goes back to its start. */
#define XF_WORDS 128
#define XF_GUARD 64
#define XF_FILL  0xA5A5A5A5u
static u32 xf[XF_WORDS + XF_GUARD];
static FxU32 *x_ptr, *x_seg;          /* *fifoPtr; where this lap began */
static FxI32 x_room;                  /* *fifoRoom */
static FxU32 x_pm, x_hdr, x_serial = 0x5E1A10u;
static FxI32 x_vb;
static FxV2XTransport xt;
static u32 xs[1 << 15], xs_n;
static u32 x_gets, x_makerooms, x_wraps, x_forgets;
static u32 x_open_at_call;            /* a Glide entry found a word written past *fifoPtr */
static u32 x_room_drift;              /* *fifoRoom was not the bytes from *fifoPtr to the end */
static u32 x_draw_unforgotten;        /* a grDraw* after packets, no forget() in between */
static u32 x_forgot_at;               /* committed words at the last forget() */
static int x_refuse_room;             /* stepcroom: refuse the first wrap */
static int x_bump_serial;             /* stepcserial: move the serial at the first wrap */
static u32 x_refused, x_bumped;
static u32 x_bump_at, x_bump_pending; /* committed words when the serial moved */
static u32 x_after_serial;            /* words committed after it, before Glide ran again */
static u32 win_open;                  /* grSstWinOpen .. grSstWinClose */

static u32 x_committed(void)
{
    return x_ptr ? xs_n + (u32)(x_ptr - x_seg) : xs_n;
}
static void x_fill(void)
{
    u32 i;
    for (i = 0; i < XF_WORDS + XF_GUARD; i++)
        xf[i] = XF_FILL;
}
/* at every Glide entry: no packet open, the room right */
static void x_check(void)
{
    const FxU32 *p;
    if (!x_ptr)
        return;
    if (x_ptr < xf || x_ptr > xf + XF_WORDS) {
        x_room_drift++;
        return;
    }
    for (p = x_ptr; p < xf + XF_WORDS + XF_GUARD; p++)
        if (*p != XF_FILL) {
            x_open_at_call++;
            break;
        }
    if (x_room != (FxI32)((xf + XF_WORDS - x_ptr) * 4))
        x_room_drift++;
}
static void x_lap(void)
{
    const FxU32 *p;
    for (p = x_seg; p < x_ptr; p++) {
        if (xs_n == sizeof xs / sizeof xs[0])
            fail("the FIFO stream outgrew the harness");
        xs[xs_n++] = *p;
    }
    x_seg = x_ptr;
}
static void WINAPI x_makeroom(FxI32 bytes)
{
    x_makerooms++;
    x_check();
    if (bytes <= 0 || bytes > XF_WORDS * 4 || x_room >= bytes)
        return;
    if (x_refuse_room && !x_refused) {
        x_refused++;                    /* this once: no room made */
        return;
    }
    x_lap();
    x_fill();
    x_ptr = x_seg = xf;
    x_room = XF_WORDS * 4;
    x_wraps++;
    if (x_bump_serial && !x_bumped) {
        x_bumped++;
        x_serial++;                     /* Glide's state moved while it made room */
        x_bump_at = x_committed();
        x_bump_pending = 1;
    }
}
static void WINAPI x_forget(void)
{
    x_forgets++;
    x_check();
    x_forgot_at = x_committed();
}
static const FxV2XTransport *WINAPI x_get(FxU32 abi)
{
    x_gets++;
    x_check();
    if (x_null || abi != FXV2X_ABI || !win_open)
        return 0;
    return &xt;
}
static u32 x_get_addr(void)
{
    return (u32)x_get;
}
/* grSstWinOpen: the layout Glide would give an untextured, packed-colour vertex with Z and W
 * (X Y ARGB Z Wb), with culling off: Glide's header then has ping-pong off */
static void x_open(void)
{
    x_fill();
    x_ptr = x_seg = xf;
    x_room = XF_WORDS * 4;
    x_pm = MGL_PKT3_P_RGB | MGL_PKT3_P_A | MGL_PKT3_P_Z | MGL_PKT3_P_WFBI |
           MGL_PKT3_PACKEDCOLOR;
    x_hdr = MGL_PKT3_NOPINGPONG | x_pm | MGL_PKT3_TYPE;
    x_vb = 5 * 4;
    xt.abi = x_abi;
    xt.size = (FxU32)sizeof xt;
    xt.fifoPtr = &x_ptr;
    xt.fifoRoom = &x_room;
    xt.cullStripHdr = &x_hdr;
    xt.paramMask = &x_pm;
    xt.vertexBytes = &x_vb;
    xt.stateSerial = &x_serial;
    xt.flags = x_flags;
    xt.makeRoom = (void (*)(FxI32))(void *)x_makeroom;
    xt.forget = (void (*)(void))(void *)x_forget;
}

/* the glide2x functions: a counter each */
#define GI_ENUM(n, p) GI_##n,
enum { MGL_GLIDE_DEF(GI_ENUM) GI_N };
#define GI_NAME(n, p) #n,
static const char *const gname[GI_N] = { MGL_GLIDE_DEF(GI_NAME) };
static u32 gcount[GI_N];
static void glide_entry(int i)
{
    gcount[i]++;
    x_check();
    if (x_bump_pending) {               /* Glide runs: whatever mglx does next it validated */
        if (x_committed() != x_bump_at)
            x_after_serial++;
        x_bump_pending = 0;
    }
}

/* the generic fakes: count, pop, return 0 */
#define GP0  (void)
#define GP4  (u32 a)
#define GP8  (u32 a, u32 b)
#define GP12 (u32 a, u32 b, u32 c)
#define GP16 (u32 a, u32 b, u32 c, u32 d)
#define GP20 (u32 a, u32 b, u32 c, u32 d, u32 e)
#define GP24 (u32 a, u32 b, u32 c, u32 d, u32 e, u32 f)
#define GP28 (u32 a, u32 b, u32 c, u32 d, u32 e, u32 f, u32 g)
#define GP32 (u32 a, u32 b, u32 c, u32 d, u32 e, u32 f, u32 g, u32 h)
#define GP36 (u32 a, u32 b, u32 c, u32 d, u32 e, u32 f, u32 g, u32 h, u32 i)
#define GP40 (u32 a, u32 b, u32 c, u32 d, u32 e, u32 f, u32 g, u32 h, u32 i, u32 j)
#define GG_DEF(n, p) static u32 WINAPI gg_##n GP##p { glide_entry(GI_##n); return 0; }
MGL_GLIDE_DEF(GG_DEF)
#define GG_ROW(n, p) { "_" #n "@" #p, (void *)gg_##n },
static const struct {
    const char *name;
    void *fn;
} gbind[] = { MGL_GLIDE_DEF(GG_ROW) };

/* the draws, printed as they come: "DRAW tri <45 words>" or "DRAW poly <n> <15n words>" */
static void draw_vtx(const GrVertex *v)
{
    const u32 *w = (const u32 *)v;
    int i;
    for (i = 0; i < 15; i++) {
        outs(" ");
        outh(w[i]);
    }
}
static void draw_entry(int i)
{
    glide_entry(i);
    if ((x_flags & FXV2X_FLAG_V2TC) && x_committed() != x_forgot_at)
        x_draw_unforgotten++;
}
static u32 WINAPI gf_grDrawTriangle(const GrVertex *a, const GrVertex *b, const GrVertex *c)
{
    draw_entry(GI_grDrawTriangle);
    outs("DRAW tri");
    draw_vtx(a);
    draw_vtx(b);
    draw_vtx(c);
    outs("\n");
    return 0;
}
static u32 WINAPI gf_grDrawPolygonVertexList(int n, const GrVertex *list)
{
    int i;
    draw_entry(GI_grDrawPolygonVertexList);
    outs("DRAW poly ");
    outu((u32)n);
    for (i = 0; i < n; i++)
        draw_vtx(&list[i]);
    outs("\n");
    return 0;
}
static u32 WINAPI gf_grDrawLine(const GrVertex *a, const GrVertex *b)
{
    draw_entry(GI_grDrawLine);
    outs("DRAW line");
    draw_vtx(a);
    draw_vtx(b);
    outs("\n");
    return 0;
}
static u32 WINAPI gf_grDrawPoint(const GrVertex *a)
{
    draw_entry(GI_grDrawPoint);
    outs("DRAW point");
    draw_vtx(a);
    outs("\n");
    return 0;
}
/* one Voodoo 2: 4 MB frame buffer, two TMUs of 4 MB */
static u32 WINAPI gf_grSstQueryHardware(GrHwConfiguration *hw)
{
    glide_entry(GI_grSstQueryHardware);
    if (!glide_mode)
        return 0;
    memset(hw, 0, sizeof *hw);
    hw->num_sst = 1;
    hw->SSTs[0].type = GR_SSTTYPE_Voodoo2;
    hw->SSTs[0].sstBoard.Voodoo2Config.fbRam = 4;
    hw->SSTs[0].sstBoard.Voodoo2Config.nTexelfx = 2;
    hw->SSTs[0].sstBoard.Voodoo2Config.tmuConfig[0].tmuRam = 4;
    hw->SSTs[0].sstBoard.Voodoo2Config.tmuConfig[1].tmuRam = 4;
    return 1;
}
static u32 WINAPI gf_grSstWinOpen(u32 hwnd, u32 res, u32 ref, u32 cf, u32 org, u32 nc, u32 na)
{
    (void)res, (void)ref, (void)cf, (void)org, (void)nc, (void)na;
    glide_entry(GI_grSstWinOpen);
    if (!glide_mode || hwnd != FAKE_HWND || win_open)
        return 0;
    win_open = 1;
    x_open();
    return 1;
}
static u32 WINAPI gf_grSstWinClose(void)
{
    glide_entry(GI_grSstWinClose);
    if (win_open && x_ptr)
        x_lap();
    win_open = 0;
    return 0;
}
static u32 WINAPI gf_grSstControl(u32 code)
{
    (void)code;
    glide_entry(GI_grSstControl);
    return 1;
}
static const struct {
    const char *name;
    void *fn;
} gown[] = {
    { "_grDrawTriangle@12", (void *)gf_grDrawTriangle },
    { "_grDrawPolygonVertexList@8", (void *)gf_grDrawPolygonVertexList },
    { "_grDrawLine@8", (void *)gf_grDrawLine },
    { "_grDrawPoint@4", (void *)gf_grDrawPoint },
    { "_grSstQueryHardware@4", (void *)gf_grSstQueryHardware },
    { "_grSstWinOpen@28", (void *)gf_grSstWinOpen },
    { "_grSstWinClose@0", (void *)gf_grSstWinClose },
    { "_grSstControl@4", (void *)gf_grSstControl },
};
static void *glide_fake(const char *name)
{
    u32 j;
    for (j = 0; j < sizeof gown / sizeof gown[0]; j++)
        if (seq(name, gown[j].name))
            return gown[j].fn;
    for (j = 0; j < sizeof gbind / sizeof gbind[0]; j++)
        if (seq(name, gbind[j].name))
            return gbind[j].fn;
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
    { "USER32.dll", "WindowFromDC", (void *)u_WindowFromDC },
    { "USER32.dll", "GetClientRect", (void *)u_GetClientRect },
    { "USER32.dll", "GetWindowLongA", (void *)u_GetWindowLongA },
    { "USER32.dll", "SetWindowLongA", (void *)u_SetWindowLongA },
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
                if (!fn && sieq(dll, "glide2x.dll"))
                    fn = glide_fake(name);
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
static u32 fpu_cw_changed, fpu_stack_dirty, gl_bad_pops;
static void report_glide(void)
{
    u32 i;
    if (win_open && x_ptr)
        x_lap();
    x_check();
    outs("XPORT ");
    outh(x_pm);
    outs(" ");
    outh(x_hdr);
    outs(" ");
    outu((u32)x_vb);
    outs("\nXSTATS gets=");
    outu(x_gets);
    outs(" makerooms=");
    outu(x_makerooms);
    outs(" wraps=");
    outu(x_wraps);
    outs(" forgets=");
    outu(x_forgets);
    outs(" open_at_call=");
    outu(x_open_at_call);
    outs(" room_drift=");
    outu(x_room_drift);
    outs(" draw_unforgotten=");
    outu(x_draw_unforgotten);
    outs(" refused=");
    outu(x_refused);
    outs(" bumped=");
    outu(x_bumped);
    outs(" after_serial=");
    outu(x_after_serial + x_bump_pending * (x_committed() != x_bump_at));
    outs("\nFPU cw_changed=");
    outu(fpu_cw_changed);
    outs(" stack_dirty=");
    outu(fpu_stack_dirty);
    outs("\nGLBADPOP ");
    outu(gl_bad_pops);
    outs("\n");
    for (i = 0; i < GI_N; i++)
        if (gcount[i]) {
            outs("GLIDE ");
            outs(gname[i]);
            outs(" ");
            outu(gcount[i]);
            outs("\n");
        }
    for (i = 0; i < ncall[F_GMH] && i < 8; i++) {
        outs("GMH ");
        outs(gmh_name[i]);
        outs("\n");
    }
    for (i = 0; i < ncall[F_GPA] && i < 8; i++) {
        outs("GPA ");
        outs(gpa_name[i]);
        outs("\n");
    }
    outs("STREAM ");
    outu(xs_n);
    for (i = 0; i < xs_n; i++) {
        outs(i % 16 ? " " : "\nW ");
        outh(xs[i]);
    }
    outs("\n");
}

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
    outs("\n");
    if (glide_mode)
        report_glide();
    outs("END ");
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

/* ---- a normal build: a context and the scenes -------------------------------------------- */
#define GLE_TRIANGLES      4u
#define GLE_TRIANGLE_STRIP 5u
#define GLE_TRIANGLE_FAN   6u
#define GLE_QUADS          7u
#define GLE_QUAD_STRIP     8u
#define GLE_POLYGON        9u

static u32 fbits(float f)
{
    union {
        float f;
        u32 u;
    } x;
    x.f = f;
    return x.u;
}
static u32 fpu_cw(void)
{
    u16 cw;
    __asm__ __volatile__("fnstcw %0" : "=m"(cw));
    return cw;
}
static void fpu_set_cw(u32 v)
{
    u16 cw = (u16)v;
    __asm__ __volatile__("fldcw %0" : : "m"(cw));
}
/* the x87 tag word: 0xFFFF when the register stack is empty */
static u32 fpu_tags(void)
{
    u32 env[7];
    u16 cw;
    __asm__ __volatile__("fnstcw %0" : "=m"(cw));
    __asm__ __volatile__("fnstenv %0" : "=m"(env));
    __asm__ __volatile__("fldcw %0" : : "m"(cw));     /* fnstenv masked every exception */
    return env[2] & 0xFFFFu;
}

/* an export called with n stack arguments: its pop, the control word and the x87 stack */
static u32 glc(const char *name, u32 n, u32 a0, u32 a1, u32 a2, u32 a3, int show)
{
    u32 args[4], popped = 0, eax, cw0;
    void *fn = export_named(name);
    if (!fn) {
        outs("NOEXPORT ");
        outs(name);
        outs("\n");
        fail("an export the scenes need");
    }
    args[0] = a0, args[1] = a1, args[2] = a2, args[3] = a3;
    cw0 = fpu_cw();
    eax = call_std(fn, args, n, &popped);
    if (fpu_cw() != cw0) {
        fpu_cw_changed++;
        fpu_set_cw(cw0);
    }
    if (fpu_tags() != 0xFFFFu) {
        fpu_stack_dirty++;
        __asm__ __volatile__("fninit");
        fpu_set_cw(cw0);
    }
    if (popped != 4 * n) {
        gl_bad_pops++;
        outs("BADPOP ");
        outs(name);
        outs("\n");
    }
    if (show)
        call_line(name, popped, eax);
    return eax;
}

/* the colour of vertex i of batch b: a spread over 0..1, exact values among them, and the
 * first vertex of every batch out of range (GL clamps it, or the packing does) */
static void scene_colour(int b, int i)
{
    float r = (float)((i * 7 + b * 3) % 11) / 10.0f;
    float g = (float)((i * 5 + 1) % 13) / 12.0f;
    float bl = (float)((i * 3 + b + 2) % 9) / 8.0f;
    float a = (float)((i * 11 + 5) % 17) / 16.0f;
    if (i == 0)
        r = 1.25f, bl = -0.25f;
    glc("glColor4f", 4, fbits(r), fbits(g), fbits(bl), fbits(a), 0);
}

static void batch(u32 prim, int b, int n, const float (*v)[3])
{
    int i;
    outs("BATCH ");
    outu(prim);
    outs(" ");
    outu((u32)n);
    outs(" ");
    outu(x_committed());
    outs("\n");
    glc("glBegin", 1, prim, 0, 0, 0, 0);
    for (i = 0; i < n; i++) {
        scene_colour(b, i);
        glc("glVertex3f", 3, fbits(v[i][0]), fbits(v[i][1]), fbits(v[i][2]), 0, 0);
    }
    glc("glEnd", 0, 0, 0, 0, 0, 0);
    outs("BATCH-END ");
    outu(x_committed());
    outs("\n");
}

static const float s_tris[9][3] = {
    { -0.9f, -0.9f, 0.1f }, { -0.5f, -0.9f, 0.2f }, { -0.7f, -0.5f, 0.3f },
    { 0.1f, 0.1f, -0.4f },  { 0.6f, 0.2f, -0.2f },  { 0.3f, 0.7f, 0.0f },
    { 0.2f, -0.6f, 0.5f },  { 1.5f, -0.5f, 0.4f },  { 0.4f, -0.1f, 0.6f },   /* 1.5: outside */
};
static const float s_fan6[6][3] = {
    { 0.0f, 0.0f, 0.0f },  { 0.5f, 0.0f, 0.1f },  { 0.35f, 0.35f, 0.2f },
    { 0.0f, 0.5f, 0.3f },  { -0.35f, 0.35f, 0.4f }, { -0.5f, 0.0f, 0.5f },
};
static const float s_quads[8][3] = {
    { -0.8f, -0.8f, 0.0f }, { -0.4f, -0.8f, 0.1f }, { -0.4f, -0.4f, 0.2f }, { -0.8f, -0.4f, 0.3f },
    { 0.4f, 0.4f, -0.3f },  { 0.8f, 0.4f, -0.2f },  { 0.8f, 0.8f, -0.1f },  { 0.4f, 0.8f, 0.0f },
};
static const float s_poly[5][3] = {
    { 0.0f, -0.6f, 0.0f }, { 0.55f, -0.2f, 0.1f }, { 0.35f, 0.5f, 0.2f },
    { -0.35f, 0.5f, 0.3f }, { -0.55f, -0.2f, 0.4f },
};
static float s_strip[20][3], s_fan18[18][3];

static void glide_scenes(void)
{
    u32 ctx;
    int i;
    for (i = 0; i < 20; i++) {
        s_strip[i][0] = -0.95f + 0.1f * (float)i;
        s_strip[i][1] = (i & 1) ? 0.3f : -0.3f + 0.01f * (float)i;
        s_strip[i][2] = -0.9f + 0.09f * (float)i;
    }
    s_fan18[0][0] = 0.0f, s_fan18[0][1] = -0.9f, s_fan18[0][2] = 0.0f;
    for (i = 1; i < 18; i++) {
        float x = -0.9f + 0.1125f * (float)(i - 1);
        s_fan18[i][0] = x;
        s_fan18[i][1] = 0.8f - 0.5f * x * x;
        s_fan18[i][2] = 0.05f * (float)i - 0.4f;
    }
    if (cw24)
        fpu_set_cw(0x007Fu);   /* Quake II's: PC24, round to nearest, exceptions masked */
    ctx = glc("wglCreateContext", 1, FAKE_HDC, 0, 0, 0, 1);
    if (!ctx) {
        outs("NO-CONTEXT\n");
        return;
    }
    glc("wglMakeCurrent", 2, FAKE_HDC, ctx, 0, 0, 1);
    batch(GLE_TRIANGLES, 0, 6, s_tris);
    batch(GLE_TRIANGLE_STRIP, 1, 5, (const float (*)[3])s_strip);
    batch(GLE_TRIANGLE_FAN, 2, 6, s_fan6);
    batch(GLE_QUADS, 3, 8, s_quads);
    batch(GLE_POLYGON, 4, 5, s_poly);
    batch(GLE_TRIANGLE_STRIP, 5, 20, (const float (*)[3])s_strip);
    batch(GLE_TRIANGLE_FAN, 6, 18, (const float (*)[3])s_fan18);
    batch(GLE_QUAD_STRIP, 7, 6, (const float (*)[3])s_strip);
    batch(GLE_TRIANGLES, 8, 9, s_tris);
    glc("wglMakeCurrent", 2, 0, 0, 0, 0, 1);
    glc("wglDeleteContext", 1, ctx, 0, 0, 0, 1);
    if (cw24)
        fpu_set_cw(0x037Fu);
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
    else if (seq(sc, "stepc"))
        glide_mode = 1;
    else if (seq(sc, "stepc24"))
        glide_mode = 1, cw24 = 1;
    else if (seq(sc, "stepcv"))
        glide_mode = 1, setenv_("MGLX_VALIDATE", "1");
    else if (seq(sc, "stepcasm"))
        glide_mode = 1, setenv_("MGLX_EMIT", "asm");
    else if (seq(sc, "stepcnov2tc"))
        glide_mode = 1, x_flags = 0;
    else if (seq(sc, "stepcroom"))
        glide_mode = 1, x_refuse_room = 1;
    else if (seq(sc, "stepcserial"))
        glide_mode = 1, x_bump_serial = 1;
    else if (seq(sc, "stepb"))
        glide_mode = 1, setenv_("MGLX_TRANSPORT", "0");
    else if (seq(sc, "stepbnoexp"))
        glide_mode = 1, x_export = 0;
    else if (seq(sc, "stepbnull"))
        glide_mode = 1, x_null = 1;
    else if (seq(sc, "stepbabi"))
        glide_mode = 1, x_abi = 2;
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

    if (glide_mode)
        glide_scenes();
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
