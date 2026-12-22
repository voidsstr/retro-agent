/* SPDX-License-Identifier: MIT */
/*
 * mglprobe.c - a Win32 OpenGL 1.1 test program for MiniGL drivers: mglx and 3dfx's builds.
 *
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence.
 *
 * mglprobe loads a MiniGL by file name with LoadLibrary and GetProcAddress, the way Quake II
 * loads its gl_driver. It creates its window, pixel format and context in Quake II's order,
 * then runs the cases listed in probe_cases.h. Each case draws known geometry in a known state
 * and reads the result back with glGetString, glGetFloatv and glReadPixels. The results are
 * plain-text records; README.md documents the format and every record. Every frame carries a
 * tag: its frame number, drawn as black and white cells at the top right. A capture taken
 * outside the driver (FX_V2_SHOT in our glide2x) can therefore be matched to its frame.
 *
 * The cases assume the OpenGL 1.1 specification's rules, and nothing more. Where a MiniGL may
 * do something else, the probe does not guess: it records what it reads back.
 *
 * Build: build.sh (mingw, -march=pentium, no C runtime; it imports only kernel32 and user32).
 * The case code is in case_*.c, included at the end of this file.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include "probe_gl.h"
#include "probe_fmt.h"
#include "probe_cases.h"

#define PROBE_VERSION "0.1"

/* ---- the little C runtime this program needs ---- */

__attribute__((optimize("no-tree-loop-distribute-patterns")))
void *memset(void *d, int c, size_t n)
{
    unsigned char *p = (unsigned char *)d;
    while (n--)
        *p++ = (unsigned char)c;
    return d;
}

__attribute__((optimize("no-tree-loop-distribute-patterns")))
void *memcpy(void *d, const void *s, size_t n)
{
    unsigned char *p = (unsigned char *)d;
    const unsigned char *q = (const unsigned char *)s;
    while (n--)
        *p++ = *q++;
    return d;
}

static unsigned s_len(const char *s)
{
    unsigned n = 0;
    while (s[n])
        n++;
    return n;
}

static char s_lc(char c)
{
    return (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
}

static int s_eq(const char *a, const char *b)
{
    while (*a && *a == *b) {
        a++;
        b++;
    }
    return *a == *b;
}

static int s_istr(const char *h, const char *n)
{
    unsigned i, k;
    for (i = 0; h[i]; i++) {
        for (k = 0; n[k] && h[i + k] && s_lc(h[i + k]) == s_lc(n[k]); k++)
            ;
        if (!n[k])
            return 1;
    }
    return 0;
}

static void s_cpy(char *d, const char *s, unsigned cap)
{
    unsigned i = 0;
    if (!cap)
        return;
    while (s[i] && i + 1 < cap) {
        d[i] = s[i];
        i++;
    }
    d[i] = 0;
}

static void s_cat(char *d, const char *s, unsigned cap)
{
    unsigned n = s_len(d);
    if (n < cap)
        s_cpy(d + n, s, cap - n);
}

static int s_atoi(const char *s)
{
    int v = 0, neg = 0;
    if (*s == '-') {
        neg = 1;
        s++;
    }
    while (*s >= '0' && *s <= '9')
        v = v * 10 + (*s++ - '0');
    return neg ? -v : v;
}

/* comma-separated list membership */
static int list_has(const char *list, const char *id)
{
    unsigned n = s_len(id);
    const char *p = list;
    while (*p) {
        unsigned k = 0;
        while (p[k] && p[k] != ',')
            k++;
        if (k == n) {
            unsigned i;
            for (i = 0; i < n && p[i] == id[i]; i++)
                ;
            if (i == n)
                return 1;
        }
        p += k;
        if (*p == ',')
            p++;
    }
    return 0;
}

/* append ",s" (or "s" to an empty list) */
static void lst_add(char *l, unsigned cap, const char *s)
{
    if (l[0])
        s_cat(l, ",", cap);
    s_cat(l, s, cap);
}

/* ---- options ---- */

static char o_dll[MAX_PATH] = "3dfxgl.dll";
static char o_out[MAX_PATH] = "mglprobe";
static char o_only[1024], o_skip[1024], o_from[64], o_bad[512];
static int o_risky, o_calls = 1, o_dump = 1, o_fpu = 24, o_windowed, o_cds, o_pfd = -1;
static int o_swapint = -1, o_readmode = -1, o_pause = 100, o_m1, o_sentinel = 1, o_wd = 120;
static int o_list, o_sync = 1;
static int gw = 640, gh = 480;

static const char *g_clp;
static char g_cmdline[2048];

static int next_tok(char *out, unsigned cap)
{
    unsigned n = 0;
    while (*g_clp == ' ' || *g_clp == '\t')
        g_clp++;
    if (!*g_clp)
        return 0;
    if (*g_clp == '"') {
        g_clp++;
        while (*g_clp && *g_clp != '"') {
            if (n + 1 < cap)
                out[n++] = *g_clp;
            g_clp++;
        }
        if (*g_clp == '"')
            g_clp++;
    } else {
        while (*g_clp && *g_clp != ' ' && *g_clp != '\t') {
            if (n + 1 < cap)
                out[n++] = *g_clp;
            g_clp++;
        }
    }
    out[n] = 0;
    return 1;
}

static int opt_int(void)
{
    char t[32];
    if (!next_tok(t, sizeof t))
        return 0;
    return s_atoi(t);
}

static void opt_parse(void)
{
    char tok[MAX_PATH];
    g_clp = GetCommandLineA();
    s_cpy(g_cmdline, g_clp, sizeof g_cmdline);
    next_tok(tok, sizeof tok); /* the program itself */
    while (next_tok(tok, sizeof tok)) {
        if (tok[0] != '-') {
            s_cpy(o_dll, tok, sizeof o_dll);
        } else if (s_eq(tok, "-o")) {
            next_tok(o_out, sizeof o_out);
        } else if (s_eq(tok, "-only")) {
            next_tok(o_only, sizeof o_only);
        } else if (s_eq(tok, "-skip")) {
            next_tok(o_skip, sizeof o_skip);
        } else if (s_eq(tok, "-from")) {
            next_tok(o_from, sizeof o_from);
        } else if (s_eq(tok, "-risky")) {
            o_risky = 1;
        } else if (s_eq(tok, "-calls")) {
            o_calls = opt_int();
        } else if (s_eq(tok, "-dump")) {
            o_dump = opt_int();
        } else if (s_eq(tok, "-fpu")) {
            char t[16];
            next_tok(t, sizeof t);
            o_fpu = s_eq(t, "keep") ? 0 : s_atoi(t);
        } else if (s_eq(tok, "-mode")) {
            char t[32], *x;
            next_tok(t, sizeof t);
            for (x = t; *x && *x != 'x'; x++)
                ;
            if (*x == 'x') {
                gw = s_atoi(t);
                gh = s_atoi(x + 1);
            }
            if (gw < 640 || gh < 480) {
                lst_add(o_bad, sizeof o_bad, "mode-below-640x480");
                gw = 640;
                gh = 480;
            }
        } else if (s_eq(tok, "-windowed")) {
            o_windowed = 1;
        } else if (s_eq(tok, "-cds")) {
            o_cds = 1;
        } else if (s_eq(tok, "-pfd")) {
            char t[16];
            next_tok(t, sizeof t);
            o_pfd = s_eq(t, "gdi") ? 1 : s_eq(t, "dll") ? 0 : -1;
        } else if (s_eq(tok, "-swapinterval")) {
            o_swapint = opt_int();
        } else if (s_eq(tok, "-readmode")) {
            char t[16];
            next_tok(t, sizeof t);
            o_readmode = s_eq(t, "back") ? 0 : s_eq(t, "front") ? 1 : -1;
        } else if (s_eq(tok, "-pause")) {
            o_pause = opt_int();
        } else if (s_eq(tok, "-m1")) {
            o_m1 = 1;
        } else if (s_eq(tok, "-sentinel")) {
            o_sentinel = opt_int();
        } else if (s_eq(tok, "-watchdog")) {
            o_wd = opt_int();
        } else if (s_eq(tok, "-sync")) {
            o_sync = opt_int();
        } else if (s_eq(tok, "-list")) {
            o_list = 1;
        } else {
            lst_add(o_bad, sizeof o_bad, tok + 1);
        }
    }
}

/* ---- output: the results file, the call log, raw dumps ---- */

typedef struct ofile {
    HANDLE h;
    char *buf;
    unsigned len, cap;
} ofile;

static char g_rbuf[65536], g_cbuf[65536];
static ofile g_res = { INVALID_HANDLE_VALUE, g_rbuf, 0, sizeof g_rbuf };
static ofile g_cal = { INVALID_HANDLE_VALUE, g_cbuf, 0, sizeof g_cbuf };
static volatile LONG g_busy;
static char g_line[48 * 1024];
static char g_cline[4096];

static void of_raw(ofile *f, const char *p, unsigned n)
{
    DWORD w;
    if (f->h != INVALID_HANDLE_VALUE && n)
        WriteFile(f->h, p, n, &w, NULL);
}

static void of_flush(ofile *f, int sync)
{
    if (f->len) {
        of_raw(f, f->buf, f->len);
        f->len = 0;
    }
    if (sync && f->h != INVALID_HANDLE_VALUE)
        FlushFileBuffers(f->h);
}

static void of_write(ofile *f, const char *p, unsigned n)
{
    if (f->h == INVALID_HANDLE_VALUE)
        return;
    if (f->len + n > f->cap)
        of_flush(f, 0);
    if (n > f->cap) {
        of_raw(f, p, n);
        return;
    }
    memcpy(f->buf + f->len, p, n);
    f->len += n;
}

static void vrec(ofile *f, const char *tag, const char *fmt, __builtin_va_list ap)
{
    pf_buf b;
    g_busy = 1;
    pf_init(&b, g_line, sizeof g_line);
    pf_line(&b, tag, fmt, ap);
    if (b.overflow) {
        pf_init(&b, g_line, sizeof g_line);
        pf_s(&b, "err what=line-overflow tag=");
        pf_word(&b, tag);
        pf_s(&b, "\r\n");
    }
    of_write(f, b.p, b.len);
    g_busy = 0;
}

/* one record in the results file */
static void rec(const char *tag, const char *fmt, ...)
{
    __builtin_va_list ap;
    __builtin_va_start(ap, fmt);
    vrec(&g_res, tag, fmt, ap);
    __builtin_va_end(ap);
}

/* one record in both files: case, frame and swap markers line the call log up with results */
static void mark(const char *tag, const char *fmt, ...)
{
    __builtin_va_list ap;
    __builtin_va_start(ap, fmt);
    vrec(&g_res, tag, fmt, ap);
    __builtin_va_end(ap);
    if (o_calls) {
        __builtin_va_start(ap, fmt);
        vrec(&g_cal, tag, fmt, ap);
        __builtin_va_end(ap);
    }
}

static void out_flush(void)
{
    g_busy = 1;
    of_flush(&g_res, o_sync);
    of_flush(&g_cal, 0);
    g_busy = 0;
}

static HANDLE open_w(const char *path)
{
    return CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS,
                       FILE_ATTRIBUTE_NORMAL, NULL);
}

/* the file name part of the output prefix: dump records name files relative to the results */
static const char *out_base(void)
{
    const char *b = o_out, *p;
    for (p = o_out; *p; p++)
        if (*p == '\\' || *p == '/' || *p == ':')
            b = p + 1;
    return b;
}

/* ---- memory ---- */

typedef struct arena {
    unsigned char *base;
    unsigned cap, used;
    const char *name;
} arena;

static arena g_far = { 0, 6u << 20, 0, "frame" };
static arena g_car = { 0, 8u << 20, 0, "case" };

static void fatal(const char *what, unsigned v);

static void ar_init(arena *a)
{
    a->base = (unsigned char *)VirtualAlloc(NULL, a->cap, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    a->used = 0;
    if (!a->base)
        fatal("virtualalloc", a->cap);
}

static void *ar_alloc(arena *a, unsigned n)
{
    unsigned char *p;
    n = (n + 15u) & ~15u;
    if (!a->base || n > a->cap - a->used)
        fatal(a->name, n);
    p = a->base + a->used;
    a->used += n;
    return p;
}

/* ---- the x87 control word ---- */

static unsigned fpu_get(void)
{
    unsigned short cw;
    __asm__ __volatile__("fnstcw %0" : "=m"(cw));
    return cw;
}

static void fpu_set(unsigned v)
{
    unsigned short cw = (unsigned short)v;
    __asm__ __volatile__("fldcw %0" : : "m"(cw));
}

/* the word a case starts with: precision as asked, round to nearest, exceptions masked */
static unsigned fpu_want(void)
{
    if (o_fpu == 24)
        return 0x007fu;
    if (o_fpu == 53)
        return 0x027fu;
    if (o_fpu == 64)
        return 0x037fu;
    return fpu_get();
}

/* ---- the GL entry points: pointers, a table, and logged wrappers (P_name) ---- */

#define PGL_UNPAREN(...) __VA_ARGS__

#define X_V(name, params, args, lf, pop, fl) typedef void (APIENTRY *pfn_##name) params; static pfn_##name p_##name;
#define X_V0(name, fl) typedef void (APIENTRY *pfn_##name)(void); static pfn_##name p_##name;
#define X_R(ret, name, params, args, lf, rf, pop, fl) typedef ret (APIENTRY *pfn_##name) params; static pfn_##name p_##name;
#define X_R0(ret, name, rf, fl) typedef ret (APIENTRY *pfn_##name)(void); static pfn_##name p_##name;
PGL_V(X_V)
PGL_V0(X_V0)
PGL_R(X_R)
PGL_R0(X_R0)

#define I_V(name, params, args, lf, pop, fl) I_##name,
#define I_V0(name, fl) I_##name,
#define I_R(ret, name, params, args, lf, rf, pop, fl) I_##name,
#define I_R0(ret, name, rf, fl) I_##name,
enum { PGL_V(I_V) PGL_V0(I_V0) PGL_R(I_R) PGL_R0(I_R0) I_COUNT };

typedef struct pgl_fn {
    const char *name;
    const char *lf;
    char rf;
    int pop;
    int flags;
    void **slot;
} pgl_fn;

#define T_V(name, params, args, lf, pop, fl) { #name, lf, 0, pop, fl, (void **)&p_##name },
#define T_V0(name, fl) { #name, "", 0, 0, fl, (void **)&p_##name },
#define T_R(ret, name, params, args, lf, rf, pop, fl) { #name, lf, rf, pop, fl, (void **)&p_##name },
#define T_R0(ret, name, rf, fl) { #name, "", rf, 0, fl, (void **)&p_##name },
static const pgl_fn g_fn[I_COUNT + 1] = { PGL_V(T_V) PGL_V0(T_V0) PGL_R(T_R) PGL_R0(T_R0) { 0, 0, 0, 0, 0, 0 } };

static unsigned char g_miss[I_COUNT], g_refused[I_COUNT];
static int g_how[I_COUNT]; /* 0 absent, 1 plain export, 2 name@N, 3 _name@N, 4 wglGetProcAddress */
static unsigned g_ncalls;
static volatile int g_cur_gl = -1;

static int pgl_pre(int i)
{
    if (!*g_fn[i].slot) {
        g_miss[i] = 1;
        return 0;
    }
    if (o_m1 && !(g_fn[i].flags & (PGLF_M1 | PGLF_EXT))) {
        g_refused[i] = 1;
        return 0;
    }
    g_ncalls++;
    g_cur_gl = i;
    return 1;
}

static void pgl_post(void)
{
    g_cur_gl = -1;
}

/* the call log line, written before the call so that a crash inside it is attributed */
static void pgl_log(int i, ...)
{
    __builtin_va_list ap;
    const char *lf = g_fn[i].lf;
    pf_buf b;
    __builtin_va_start(ap, i);
    g_busy = 1;
    pf_init(&b, g_cline, sizeof g_cline);
    pf_s(&b, "call ");
    pf_u(&b, g_ncalls);
    pf_ch(&b, ' ');
    pf_s(&b, g_fn[i].name);
    while (*lf) {
        char c = *lf++;
        pf_ch(&b, ' ');
        switch (c) {
        case 'e':
            pf_e(&b, __builtin_va_arg(ap, unsigned));
            break;
        case 'x':
            pf_x(&b, __builtin_va_arg(ap, unsigned));
            break;
        case 'i':
            pf_i(&b, __builtin_va_arg(ap, int));
            break;
        case 'u':
            pf_u(&b, __builtin_va_arg(ap, unsigned));
            break;
        case 'f':
            pf_f(&b, (float)__builtin_va_arg(ap, double));
            break;
        case 'd':
            pf_d(&b, __builtin_va_arg(ap, double));
            break;
        case 'p':
            pf_p(&b, __builtin_va_arg(ap, const void *));
            break;
        case 's': {
            const char *s = __builtin_va_arg(ap, const char *);
            if (!s)
                pf_s(&b, "null");
            else if (IsBadStringPtrA(s, 256))
                pf_s(&b, "bad");
            else
                pf_quote(&b, s, 256);
            break;
        }
        case 'M':
        case 'F': {
            const unsigned *v = __builtin_va_arg(ap, const unsigned *);
            int n = 16, k;
            if (c == 'F')
                n = *lf++ - '0';
            if (!v) {
                pf_s(&b, "null");
            } else {
                for (k = 0; k < n; k++) {
                    if (k)
                        pf_ch(&b, ',');
                    pf_fbits(&b, v[k]);
                }
            }
            break;
        }
        case 'B': {
            const unsigned char *v = __builtin_va_arg(ap, const unsigned char *);
            int n = *lf++ - '0';
            if (!v)
                pf_s(&b, "null");
            else
                pf_hexbytes(&b, v, (unsigned)n);
            break;
        }
        default:
            pf_s(&b, "BADFMT");
            break;
        }
    }
    __builtin_va_end(ap);
    pf_s(&b, "\r\n");
    of_write(&g_cal, b.p, b.len);
    g_busy = 0;
}

static void pgl_ret(int i, unsigned long v)
{
    pf_buf b;
    g_busy = 1;
    pf_init(&b, g_cline, sizeof g_cline);
    pf_s(&b, "ret ");
    pf_u(&b, g_ncalls);
    pf_ch(&b, ' ');
    pf_s(&b, g_fn[i].name);
    pf_ch(&b, ' ');
    if (g_fn[i].rf == 'p')
        pf_p(&b, (const void *)v);
    else if (g_fn[i].rf == 'x')
        pf_x(&b, (unsigned)v);
    else
        pf_i(&b, (int)v);
    pf_s(&b, "\r\n");
    of_write(&g_cal, b.p, b.len);
    g_busy = 0;
}

#define W_V(name, params, args, lf, pop, fl) \
    static void __attribute__((unused)) P_##name params \
    { \
        if (!pgl_pre(I_##name)) \
            return; \
        if (o_calls) \
            pgl_log(I_##name, PGL_UNPAREN args); \
        p_##name args; \
        pgl_post(); \
    }
#define W_V0(name, fl) \
    static void __attribute__((unused)) P_##name(void) \
    { \
        if (!pgl_pre(I_##name)) \
            return; \
        if (o_calls) \
            pgl_log(I_##name, 0); \
        p_##name(); \
        pgl_post(); \
    }
#define W_R(ret, name, params, args, lf, rf, pop, fl) \
    static ret __attribute__((unused)) P_##name params \
    { \
        ret r; \
        if (!pgl_pre(I_##name)) \
            return (ret)0; \
        if (o_calls) \
            pgl_log(I_##name, PGL_UNPAREN args); \
        r = p_##name args; \
        pgl_post(); \
        if (o_calls) \
            pgl_ret(I_##name, (unsigned long)r); \
        return r; \
    }
#define W_R0(ret, name, rf, fl) \
    static ret __attribute__((unused)) P_##name(void) \
    { \
        ret r; \
        if (!pgl_pre(I_##name)) \
            return (ret)0; \
        if (o_calls) \
            pgl_log(I_##name, 0); \
        r = p_##name(); \
        pgl_post(); \
        if (o_calls) \
            pgl_ret(I_##name, (unsigned long)r); \
        return r; \
    }
PGL_V(W_V)
PGL_V0(W_V0)
PGL_R(W_R)
PGL_R0(W_R0)

/* is the entry point there, and allowed (-m1 allows only milestone 1's names) */
static int have(int i)
{
    if (!*g_fn[i].slot)
        return 0;
    if (o_m1 && !(g_fn[i].flags & (PGLF_M1 | PGLF_EXT)))
        return 0;
    return 1;
}

/* ---- the case being run ---- */

typedef void (*case_fn)(void);
typedef struct pcase {
    const char *id, *qs, *topics;
    int risky;
    const char *title;
    case_fn fn;
} pcase;

#define C_DECL(id, qs, tp, rk, ti) static void case_##id(void);
PROBE_CASES(C_DECL)
#define C_ROW(id, qs, tp, rk, ti) { #id, qs, tp, rk, ti, case_##id },
static const pcase g_cases[] = { PROBE_CASES(C_ROW) { 0, 0, 0, 0, 0, 0 } };

static const pcase *g_case;
static int g_skipped;   /* 1: the case skipped itself, 2: skipped under -m1 */
static int g_dumpk;     /* dump files written by this case */
static int g_frame;     /* frames ended so far; the tag of the next is g_frame + 1 */
static int g_swaps;     /* wglSwapBuffers calls made by the probe */
static int g_rm;        /* 0: read before the swap (back buffer), 1: after it (front) */
static int g_lasttag;   /* the tag read back at the last fr_end */
static volatile DWORD g_case_t0;
static volatile int g_in_case, g_abort, g_closing;

/* the case needs every function listed; otherwise it records why and skips */
static int need(int n, ...)
{
    __builtin_va_list ap;
    char lst[512];
    int k, ok = 1, m1 = 0;
    lst[0] = 0;
    __builtin_va_start(ap, n);
    for (k = 0; k < n; k++) {
        int i = __builtin_va_arg(ap, int);
        if (!*g_fn[i].slot) {
            ok = 0;
            lst_add(lst, sizeof lst, g_fn[i].name);
        } else if (o_m1 && !(g_fn[i].flags & (PGLF_M1 | PGLF_EXT))) {
            ok = 0;
            m1 = 1;
            lst_add(lst, sizeof lst, g_fn[i].name);
        }
    }
    __builtin_va_end(ap);
    if (!ok) {
        rec("skip", "why=%s needs=%L", m1 ? "m1" : "missing", lst);
        g_skipped = m1 ? 2 : 1;
    }
    return ok;
}

/* a sub-test that needs one function: 1 if it can run, else it records the skip */
static int subneed(const char *sub, int i)
{
    if (have(i))
        return 1;
    rec("skip", "sub=%s why=%s needs=%s", sub, *g_fn[i].slot ? "m1" : "missing", g_fn[i].name);
    return 0;
}

/* ---- window, pixel format, context ---- */

static HINSTANCE g_hinst;
static HMODULE g_gl;
static HWND g_hwnd;
static HDC g_hdc;
static HGLRC g_rc;
static int g_cds_done;
static unsigned g_gl_base, g_gl_image;

static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if (m == WM_KEYDOWN && w == VK_ESCAPE)
        g_abort = 1;
    if (m == WM_CLOSE) {
        g_abort = 1;
        return 0;
    }
    return DefWindowProcA(h, m, w, l);
}

static void pump(void)
{
    MSG msg;
    while (PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) {
        if (msg.message == WM_QUIT)
            g_abort = 1;
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
}

static void pe_info(HMODULE m, unsigned *t, unsigned *img)
{
    const IMAGE_DOS_HEADER *d = (const IMAGE_DOS_HEADER *)m;
    const IMAGE_NT_HEADERS *nt;
    *t = 0;
    *img = 0;
    if (!m || d->e_magic != IMAGE_DOS_SIGNATURE)
        return;
    nt = (const IMAGE_NT_HEADERS *)((const char *)m + d->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE)
        return;
    *t = nt->FileHeader.TimeDateStamp;
    *img = nt->OptionalHeader.SizeOfImage;
}

static int file_md5(const char *path, unsigned char d[16], unsigned *size)
{
    static unsigned char buf[32768];
    HANDLE h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                           OPEN_EXISTING, 0, NULL);
    pf_md5 m;
    DWORD got;
    *size = 0;
    if (h == INVALID_HANDLE_VALUE)
        return 0;
    pf_md5_init(&m);
    while (ReadFile(h, buf, sizeof buf, &got, NULL) && got) {
        pf_md5_update(&m, buf, got);
        *size += got;
    }
    CloseHandle(h);
    pf_md5_final(&m, d);
    return 1;
}

static void rec_module(const char *tag, const char *role, HMODULE m)
{
    char path[MAX_PATH];
    unsigned char d[16];
    unsigned size, pet, img;
    path[0] = 0;
    if (m)
        GetModuleFileNameA(m, path, sizeof path);
    pe_info(m, &pet, &img);
    if (m && file_md5(path, d, &size))
        rec(tag, "role=%s path=%q base=%p size=%u md5=%m pe_time=%x image=%x", role, path, m, size,
            d, pet, img);
    else
        rec(tag, "role=%s path=%q base=%p size=0 md5=none pe_time=%x image=%x", role, path, m,
            pet, img);
}

static FARPROC gpa3(HMODULE h, const char *name, int pop, int *how)
{
    char nm[96];
    pf_buf b;
    FARPROC f = GetProcAddress(h, name);
    if (f) {
        *how = 1;
        return f;
    }
    pf_init(&b, nm, sizeof nm);
    pf_s(&b, name);
    pf_ch(&b, '@');
    pf_u(&b, (unsigned)pop);
    f = GetProcAddress(h, nm);
    if (f) {
        *how = 2;
        return f;
    }
    pf_init(&b, nm, sizeof nm);
    pf_ch(&b, '_');
    pf_s(&b, name);
    pf_ch(&b, '@');
    pf_u(&b, (unsigned)pop);
    f = GetProcAddress(h, nm);
    *how = f ? 3 : 0;
    return f;
}

static void gl_resolve(void)
{
    static char miss[2048], deco[2048];
    int i, found = 0;
    miss[0] = 0;
    deco[0] = 0;
    for (i = 0; i < I_COUNT; i++) {
        if (g_fn[i].flags & PGLF_EXT)
            continue;
        *g_fn[i].slot = (void *)gpa3(g_gl, g_fn[i].name, g_fn[i].pop, &g_how[i]);
        if (*g_fn[i].slot)
            found++;
        else
            lst_add(miss, sizeof miss, g_fn[i].name);
        if (g_how[i] > 1)
            lst_add(deco, sizeof deco, g_fn[i].name);
    }
    rec("load", "found=%i missing=%L decorated=%L", found, miss, deco);
}

/* the extension entry points come from the DLL's wglGetProcAddress, as Quake II gets them.
   gl3DfxSetPaletteEXT not answered by that name is asked for by its extension's name, as
   Hexen II asks: 3dfx's builds carry only 3DFX_set_global_palette in their table (strings;
   exports.txt's #alias, until observed: Q22), so pal_tex reaches their function too */
static void gl_resolve_ext(void)
{
    int i;
    for (i = 0; i < I_COUNT; i++) {
        PROC p;
        if (!(g_fn[i].flags & PGLF_EXT))
            continue;
        p = P_wglGetProcAddress(g_fn[i].name);
        rec("ext", "name=%s p=%p", g_fn[i].name, (const void *)p);
        if (!p && i == I_gl3DfxSetPaletteEXT) {
            p = P_wglGetProcAddress("3DFX_set_global_palette");
            rec("ext", "name=%s p=%p", "3DFX_set_global_palette", (const void *)p);
        }
        *g_fn[i].slot = (void *)p;
        g_how[i] = p ? 4 : 0;
    }
}

static int win_open(void)
{
    WNDCLASSA wc;
    RECT r, cr;
    DWORD style, ex;
    memset(&wc, 0, sizeof wc);
    wc.lpfnWndProc = wndproc;
    wc.hInstance = g_hinst;
    wc.hCursor = LoadCursorA(NULL, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)COLOR_GRAYTEXT;
    wc.lpszClassName = "Quake 2";
    if (!RegisterClassA(&wc)) {
        rec("err", "what=registerclass gle=%u", (unsigned)GetLastError());
        return 0;
    }
    if (o_windowed) {
        ex = 0;
        style = WS_OVERLAPPED | WS_BORDER | WS_CAPTION | WS_VISIBLE;
    } else {
        ex = WS_EX_TOPMOST;
        style = WS_POPUP | WS_VISIBLE;
    }
    r.left = 0;
    r.top = 0;
    r.right = gw;
    r.bottom = gh;
    AdjustWindowRect(&r, style, FALSE);
    if (o_cds && !o_windowed) {
        DEVMODEA dm;
        LONG rc;
        memset(&dm, 0, sizeof dm);
        dm.dmSize = sizeof dm;
        dm.dmPelsWidth = (DWORD)gw;
        dm.dmPelsHeight = (DWORD)gh;
        dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT;
        rc = ChangeDisplaySettingsA(&dm, CDS_FULLSCREEN);
        g_cds_done = (rc == DISP_CHANGE_SUCCESSFUL);
        rec("cds", "w=%i h=%i ret=%i", gw, gh, (int)rc);
    }
    g_hwnd = CreateWindowExA(ex, "Quake 2", "Quake 2", style, 0, 0, r.right - r.left,
                             r.bottom - r.top, NULL, NULL, g_hinst, NULL);
    if (!g_hwnd) {
        rec("err", "what=createwindow gle=%u", (unsigned)GetLastError());
        return 0;
    }
    ShowWindow(g_hwnd, SW_SHOW);
    UpdateWindow(g_hwnd);
    g_hdc = GetDC(g_hwnd);
    GetClientRect(g_hwnd, &cr);
    rec("win", "w=%i h=%i style=%x exstyle=%x client=%r windowed=%i hwnd=%p hdc=%p", gw, gh,
        (unsigned)style, (unsigned)ex, (int)cr.left, (int)cr.top, (int)(cr.right - cr.left),
        (int)(cr.bottom - cr.top), o_windowed, g_hwnd, g_hdc);
    return g_hdc != 0;
}

typedef int (WINAPI *pfn_gdi_choose)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef BOOL (WINAPI *pfn_gdi_set)(HDC, int, const PIXELFORMATDESCRIPTOR *);
typedef int (WINAPI *pfn_gdi_describe)(HDC, int, UINT, PIXELFORMATDESCRIPTOR *);

static void rec_pfd(const char *path, int idx, int set, int desc, unsigned gle,
                    const PIXELFORMATDESCRIPTOR *p)
{
    unsigned v[26];
    v[0] = p->nSize;
    v[1] = p->nVersion;
    v[2] = p->dwFlags;
    v[3] = p->iPixelType;
    v[4] = p->cColorBits;
    v[5] = p->cRedBits;
    v[6] = p->cRedShift;
    v[7] = p->cGreenBits;
    v[8] = p->cGreenShift;
    v[9] = p->cBlueBits;
    v[10] = p->cBlueShift;
    v[11] = p->cAlphaBits;
    v[12] = p->cAlphaShift;
    v[13] = p->cAccumBits;
    v[14] = p->cAccumRedBits;
    v[15] = p->cAccumGreenBits;
    v[16] = p->cAccumBlueBits;
    v[17] = p->cAccumAlphaBits;
    v[18] = p->cDepthBits;
    v[19] = p->cStencilBits;
    v[20] = p->cAuxBuffers;
    v[21] = (unsigned)(unsigned char)p->iLayerType;
    v[22] = p->bReserved;
    v[23] = p->dwLayerMask;
    v[24] = p->dwVisibleMask;
    v[25] = p->dwDamageMask;
    rec("pfd", "path=%s index=%i set=%i describe=%i gle=%u flags=%x color=%u alpha=%u depth=%u "
        "stencil=%u fields=%U", path, idx, set, desc, gle, v[2], v[4], v[11], v[18], v[19], v, 26u);
}

static int pfd_setup(void)
{
    PIXELFORMATDESCRIPTOR pfd;
    int idx, set, desc, gdi;
    unsigned gle;
    memset(&pfd, 0, sizeof pfd);
    pfd.nSize = sizeof pfd;
    pfd.nVersion = 1;
    pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    pfd.iPixelType = PFD_TYPE_RGBA;
    pfd.cColorBits = 24;
    pfd.cDepthBits = 32;
    pfd.iLayerType = PFD_MAIN_PLANE;
    rec_pfd("asked", 0, 0, 0, 0, &pfd);
    /* Quake II: a gl_driver naming opengl32 is an ICD, set up through GDI; else a MiniGL */
    gdi = o_pfd >= 0 ? o_pfd : s_istr(o_dll, "opengl32");
    if (gdi) {
        HMODULE g = LoadLibraryA("gdi32.dll");
        pfn_gdi_choose ch = (pfn_gdi_choose)(void *)GetProcAddress(g, "ChoosePixelFormat");
        pfn_gdi_set st = (pfn_gdi_set)(void *)GetProcAddress(g, "SetPixelFormat");
        pfn_gdi_describe ds = (pfn_gdi_describe)(void *)GetProcAddress(g, "DescribePixelFormat");
        if (!ch || !st || !ds) {
            rec("err", "what=gdi32-pixelformat");
            return 0;
        }
        idx = ch(g_hdc, &pfd);
        set = st(g_hdc, idx, &pfd);
        gle = (unsigned)GetLastError();
        desc = ds(g_hdc, idx, sizeof pfd, &pfd);
    } else {
        idx = P_wglChoosePixelFormat(g_hdc, &pfd);
        set = P_wglSetPixelFormat(g_hdc, idx, &pfd);
        gle = (unsigned)GetLastError();
        desc = P_wglDescribePixelFormat(g_hdc, idx, sizeof pfd, &pfd);
    }
    rec_pfd(gdi ? "gdi" : "dll", idx, set, desc, gle, &pfd);
    return idx > 0 && set;
}

static void gl_close(void)
{
    BOOL a = 0, b = 0;
    int c = 0, d = 0;
    if (g_rc) {
        a = P_wglMakeCurrent(NULL, NULL);
        b = P_wglDeleteContext(g_rc);
        g_rc = 0;
    }
    if (g_hdc) {
        c = ReleaseDC(g_hwnd, g_hdc);
        g_hdc = 0;
    }
    if (g_hwnd) {
        d = DestroyWindow(g_hwnd);
        g_hwnd = 0;
    }
    if (g_cds_done)
        ChangeDisplaySettingsA(NULL, 0);
    rec("close", "makecurrent_null=%i deletecontext=%i releasedc=%i destroywindow=%i", (int)a,
        (int)b, c, d);
    if (g_gl) {
        rec("free", "ok=%i", (int)FreeLibrary(g_gl));
        g_gl = 0;
    }
}

static int gl_open(void)
{
    static const char *mods[] = { "glide2x.dll", "glide3x.dll", "glide.dll", "opengl32.dll", 0 };
    int i, has_sep = 0;
    BOOL ok;
    for (i = 0; o_dll[i]; i++)
        if (o_dll[i] == '\\' || o_dll[i] == '/' || o_dll[i] == ':')
            has_sep = 1;
    g_gl = has_sep ? LoadLibraryExA(o_dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH) : LoadLibraryA(o_dll);
    if (!g_gl) {
        rec("err", "what=loadlibrary name=%q gle=%u", o_dll, (unsigned)GetLastError());
        return 10;
    }
    rec_module("dll", "gl", g_gl);
    pe_info(g_gl, &g_gl_base, &g_gl_image);
    g_gl_base = (unsigned)(unsigned long)g_gl;
    gl_resolve();
    if (!p_wglCreateContext || !p_wglMakeCurrent || !p_wglSwapBuffers || !p_glGetString) {
        rec("err", "what=no-wgl-entry-points");
        return 11;
    }
    if (!win_open())
        return 12;
    if (!pfd_setup())
        rec("warn", "what=pixel-format-not-set");
    g_rc = P_wglCreateContext(g_hdc);
    rec("ctx", "rc=%p gle=%u", g_rc, (unsigned)GetLastError());
    if (!g_rc)
        return 13;
    ok = P_wglMakeCurrent(g_hdc, g_rc);
    rec("current", "ok=%i gle=%u rc=%p dc=%p", (int)ok, (unsigned)GetLastError(),
        p_wglGetCurrentContext ? (const void *)P_wglGetCurrentContext() : (const void *)0,
        p_wglGetCurrentDC ? (const void *)P_wglGetCurrentDC() : (const void *)0);
    if (!ok)
        return 14;
    SetForegroundWindow(g_hwnd);
    SetFocus(g_hwnd);
    if (p_wglGetProcAddress)
        gl_resolve_ext();
    for (i = 0; mods[i]; i++) {
        HMODULE m = GetModuleHandleA(mods[i]);
        if (m && m != g_gl)
            rec_module("module", mods[i], m);
    }
    if (o_swapint >= 0) {
        if (p_wglSwapIntervalEXT)
            rec("swapint", "n=%i ret=%i", o_swapint, (int)P_wglSwapIntervalEXT(o_swapint));
        else
            rec("swapint", "n=%i ret=none", o_swapint);
    }
    return 0;
}

/* ---- state: every frame starts from the same base state ---- */

enum {
    T_DITHER = 1, T_FRONTFACE = 2, T_FOG = 4, T_POFF = 8, T_CLEARDEPTH = 16, T_CMASK = 32,
    T_TEXMAT = 64, T_PACK = 128, T_UNIT1 = 256, T_SHPAL = 512, T_HINT = 1024, T_UNPACK = 2048,
    T_ENVCOL = 4096
};
static unsigned g_touch;
static int g_pack = 4;

/*
 * The base state is OpenGL's initial state, with a pixel-exact projection: glOrtho(0, W, 0, H,
 * -1, 1), so a vertex at (x, y) lands on window coordinates (x, y), y up. Only milestone-1
 * calls are made, except to undo what a case changed with another one (the touch flags).
 * pixel_store 0 leaves the pack and unpack alignment alone (the frame tag is drawn between a
 * case's queued reads and their execution).
 */
static void st_reset_x(int pixel_store)
{
    if (g_touch & T_UNIT1) {
        if (p_glSelectTextureSGIS) {
            P_glSelectTextureSGIS(GL_TEXTURE1_SGIS);
            P_glDisable(GL_TEXTURE_2D);
            P_glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)GL_MODULATE);
            P_glBindTexture(GL_TEXTURE_2D, 0);
            P_glSelectTextureSGIS(GL_TEXTURE0_SGIS);
        }
        g_touch &= ~(unsigned)T_UNIT1;
    }
    P_glDisable(GL_TEXTURE_2D);
    P_glDisable(GL_BLEND);
    P_glDisable(GL_ALPHA_TEST);
    P_glDisable(GL_DEPTH_TEST);
    P_glDisable(GL_CULL_FACE);
    P_glDisable(GL_SCISSOR_TEST);
    P_glShadeModel(GL_SMOOTH);
    P_glDepthFunc(GL_LESS);
    P_glDepthMask(GL_TRUE);
    P_glAlphaFunc(GL_ALWAYS, 0.0f);
    P_glBlendFunc(GL_ONE, GL_ZERO);
    P_glCullFace(GL_BACK);
    P_glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)GL_MODULATE);
    P_glPolygonMode(GL_FRONT_AND_BACK, GL_FILL);
    P_glColor4f(1.0f, 1.0f, 1.0f, 1.0f);
    P_glTexCoord2f(0.0f, 0.0f);
    P_glViewport(0, 0, gw, gh);
    P_glScissor(0, 0, gw, gh);
    P_glDepthRange(0.0, 1.0);
    P_glBindTexture(GL_TEXTURE_2D, 0);
    if (g_touch & T_TEXMAT) {
        P_glMatrixMode(GL_TEXTURE);
        P_glLoadIdentity();
    }
    P_glMatrixMode(GL_PROJECTION);
    P_glLoadIdentity();
    P_glOrtho(0.0, (double)gw, 0.0, (double)gh, -1.0, 1.0);
    P_glMatrixMode(GL_MODELVIEW);
    P_glLoadIdentity();
    if (g_touch & T_DITHER)
        P_glEnable(GL_DITHER);
    if (g_touch & T_FRONTFACE)
        P_glFrontFace(GL_CCW);
    if (g_touch & T_FOG)
        P_glDisable(GL_FOG);
    if (g_touch & T_POFF) {
        P_glDisable(GL_POLYGON_OFFSET_FILL);
        P_glPolygonOffset(0.0f, 0.0f);
    }
    if (g_touch & T_CLEARDEPTH)
        P_glClearDepth(1.0);
    if (g_touch & T_CMASK)
        P_glColorMask(1, 1, 1, 1);
    if (g_touch & T_SHPAL)
        P_glDisable(GL_SHARED_TEXTURE_PALETTE_EXT);
    if (g_touch & T_HINT)
        P_glHint(GL_PERSPECTIVE_CORRECTION_HINT, GL_DONT_CARE);
    if (g_touch & T_ENVCOL) {
        static const GLfloat z[4] = { 0, 0, 0, 0 };
        P_glTexEnvfv(GL_TEXTURE_ENV, GL_TEXTURE_ENV_COLOR, z);
    }
    g_touch &= (unsigned)(T_PACK | T_UNPACK);
    if (pixel_store) {
        if (g_touch & T_PACK)
            P_glPixelStorei(GL_PACK_ALIGNMENT, 4);
        if (g_touch & T_UNPACK)
            P_glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
        g_pack = 4;
        g_touch = 0;
    }
}

static void st_reset(void)
{
    st_reset_x(1);
}

static void s_dither(int on)
{
    if (on)
        P_glEnable(GL_DITHER);
    else
        P_glDisable(GL_DITHER);
    g_touch |= T_DITHER;
}

static void s_frontface(GLenum m)
{
    P_glFrontFace(m);
    g_touch |= T_FRONTFACE;
}

static void s_unit(int u)
{
    P_glSelectTextureSGIS(u ? GL_TEXTURE1_SGIS : GL_TEXTURE0_SGIS);
    if (u)
        g_touch |= T_UNIT1;
}

static void s_pack(int a)
{
    P_glPixelStorei(GL_PACK_ALIGNMENT, a);
    g_pack = a;
    g_touch |= T_PACK;
}

static void s_texenv(GLenum mode)
{
    P_glTexEnvf(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, (GLfloat)mode);
}

/* ---- geometry ---- */

static void quad(float x0, float y0, float x1, float y1)
{
    P_glBegin(GL_QUADS);
    P_glVertex2f(x0, y0);
    P_glVertex2f(x1, y0);
    P_glVertex2f(x1, y1);
    P_glVertex2f(x0, y1);
    P_glEnd();
}

static void quadz(float x0, float y0, float x1, float y1, float z)
{
    P_glBegin(GL_QUADS);
    P_glVertex3f(x0, y0, z);
    P_glVertex3f(x1, y0, z);
    P_glVertex3f(x1, y1, z);
    P_glVertex3f(x0, y1, z);
    P_glEnd();
}

/* a quad at window depth d under the base projection (z = 1 - 2d) */
static void quadd(float x0, float y0, float x1, float y1, float d)
{
    quadz(x0, y0, x1, y1, 1.0f - 2.0f * d);
}

static void quadt(float x0, float y0, float x1, float y1, float s0, float t0, float s1, float t1)
{
    P_glBegin(GL_QUADS);
    P_glTexCoord2f(s0, t0);
    P_glVertex2f(x0, y0);
    P_glTexCoord2f(s1, t0);
    P_glVertex2f(x1, y0);
    P_glTexCoord2f(s1, t1);
    P_glVertex2f(x1, y1);
    P_glTexCoord2f(s0, t1);
    P_glVertex2f(x0, y1);
    P_glEnd();
}

static void col3(float r, float g, float b)
{
    P_glColor3f(r, g, b);
}

static void proj_px(void)
{
    P_glMatrixMode(GL_PROJECTION);
    P_glLoadIdentity();
    P_glOrtho(0.0, (double)gw, 0.0, (double)gh, -1.0, 1.0);
    P_glMatrixMode(GL_MODELVIEW);
    P_glLoadIdentity();
}

/* Quake II's 2D projection (R_SetGL2D): y down, z from -99999 to 99999 */
static void proj_q2_2d(void)
{
    P_glMatrixMode(GL_PROJECTION);
    P_glLoadIdentity();
    P_glOrtho(0.0, (double)gw, (double)gh, 0.0, -99999.0, 99999.0);
    P_glMatrixMode(GL_MODELVIEW);
    P_glLoadIdentity();
}

/*
 * Quake II's 3D projection at fov 90 on a 4:3 mode (R_SetupGL), the eye at the origin with
 * all angles 0: x is forward, y left, z up. A point (X, Y, Z) lands at x_ndc = -Y/X and
 * y_ndc = (4/3) Z/X; the near plane is X = 4 and the far plane X = 4096.
 */
static void proj_q2_3d(void)
{
    P_glMatrixMode(GL_PROJECTION);
    P_glLoadIdentity();
    P_glFrustum(-4.0, 4.0, -3.0, 3.0, 4.0, 4096.0);
    P_glMatrixMode(GL_MODELVIEW);
    P_glLoadIdentity();
    P_glRotatef(-90.0f, 1.0f, 0.0f, 0.0f);
    P_glRotatef(90.0f, 0.0f, 0.0f, 1.0f);
}

/* the Quake II world point at distance X that lands on window (xw, yw) */
static void q2pt(float xw, float yw, float X, float *Y, float *Z)
{
    *Y = -X * (2.0f * xw / (float)gw - 1.0f);
    *Z = X * 0.75f * (2.0f * yw / (float)gh - 1.0f);
}

static void v3q2(float xw, float yw, float X)
{
    float Y, Z;
    q2pt(xw, yw, X, &Y, &Z);
    P_glVertex3f(X, Y, Z);
}

/* a quad facing the eye at distance X, covering window [x0,x1] x [y0,y1], CCW on screen */
static void quad3(float x0, float y0, float x1, float y1, float X)
{
    P_glBegin(GL_QUADS);
    v3q2(x0, y0, X);
    v3q2(x1, y0, X);
    v3q2(x1, y1, X);
    v3q2(x0, y1, X);
    P_glEnd();
}

/* ---- reads ---- */

#define MAXRQ 48
typedef struct rdq {
    const char *label;
    int x, y, w, h;
    GLenum fmt, type;
    int bpp, align;
    unsigned rowb, stride, need, cap;
    unsigned char *a, *b;
    unsigned written, over;
    GLenum err;
    int frame;
} rdq;
static rdq g_rq[MAXRQ];
static int g_nrq;
static int g_pxout; /* pixels a case asked for outside its read: a bug in the probe, counted */
static unsigned char g_outside[16] = { 0xa5, 0xa5, 0xa5, 0xa5, 0xa5, 0xa5, 0xa5, 0xa5,
                                       0xa5, 0xa5, 0xa5, 0xa5, 0xa5, 0xa5, 0xa5, 0xa5 };

/* queue a read; it runs at fr_end (or rd_run), with the pack alignment set now */
static int rdx(const char *label, int x, int y, int w, int h, GLenum fmt, GLenum type, int bpp)
{
    rdq *q;
    if (g_nrq >= MAXRQ)
        fatal("too-many-reads", (unsigned)g_nrq);
    q = &g_rq[g_nrq];
    memset(q, 0, sizeof *q);
    q->label = label;
    q->x = x;
    q->y = y;
    q->w = w;
    q->h = h;
    q->fmt = fmt;
    q->type = type;
    q->bpp = bpp;
    q->align = g_pack;
    q->rowb = (unsigned)(w * bpp);
    q->stride = (q->rowb + (unsigned)q->align - 1u) / (unsigned)q->align * (unsigned)q->align;
    q->need = h > 0 ? q->stride * (unsigned)(h - 1) + q->rowb : 0;
    q->cap = q->need + 1024u + q->need / 4u;
    q->a = (unsigned char *)ar_alloc(&g_far, q->cap);
    q->b = o_sentinel ? (unsigned char *)ar_alloc(&g_far, q->cap) : 0;
    q->frame = -1;
    return g_nrq++;
}

static int rd(const char *label, int x, int y, int w, int h)
{
    return rdx(label, x, y, w, h, GL_RGB, GL_UNSIGNED_BYTE, 3);
}

/*
 * Two reads into buffers prefilled with 0xa5 and 0x5a: a byte is "written" when both reads
 * agree on it. That counts the bytes the driver wrote exactly, and catches a write past the
 * size OpenGL defines for the request (stride from GL_PACK_ALIGNMENT, the last row unpadded).
 * With -sentinel 0 there is one read, and a byte reads as written when it is not 0xa5.
 */
static void rd_exec(rdq *q)
{
    unsigned i;
    memset(q->a, 0xa5, q->cap);
    P_glReadPixels(q->x, q->y, q->w, q->h, q->fmt, q->type, q->a);
    q->err = P_glGetError();
    if (q->b) {
        memset(q->b, 0x5a, q->cap);
        P_glReadPixels(q->x, q->y, q->w, q->h, q->fmt, q->type, q->b);
        P_glGetError();
    }
    q->written = 0;
    q->over = 0;
    for (i = 0; i < q->cap; i++) {
        int wr = q->b ? (q->a[i] == q->b[i]) : (q->a[i] != 0xa5);
        if (wr) {
            if (i < q->need)
                q->written++;
            else
                q->over++;
        }
    }
    q->frame = g_frame;
}

static void dump_file(const rdq *q, const char *path)
{
    static char hdr[512];
    pf_buf b;
    ofile f;
    HANDLE h = open_w(path);
    if (h == INVALID_HANDLE_VALUE) {
        rec("err", "what=dump-open file=%q gle=%u", path, (unsigned)GetLastError());
        return;
    }
    pf_init(&b, hdr, sizeof hdr);
    pf_s(&b, "MGLPROBE-RAW 1 case=");
    pf_s(&b, g_case ? g_case->id : "none");
    pf_s(&b, " label=");
    pf_word(&b, q->label);
    pf_s(&b, " frame=");
    pf_i(&b, q->frame);
    pf_s(&b, " rect=");
    pf_i(&b, q->x);
    pf_ch(&b, ',');
    pf_i(&b, q->y);
    pf_ch(&b, ',');
    pf_i(&b, q->w);
    pf_ch(&b, ',');
    pf_i(&b, q->h);
    pf_s(&b, " fmt=");
    pf_e(&b, q->fmt);
    pf_s(&b, " type=");
    pf_e(&b, q->type);
    pf_s(&b, " align=");
    pf_i(&b, q->align);
    pf_s(&b, " stride=");
    pf_u(&b, q->stride);
    pf_s(&b, " rowbytes=");
    pf_u(&b, q->rowb);
    pf_s(&b, " need=");
    pf_u(&b, q->need);
    pf_s(&b, "\r\n");
    f.h = h;
    f.buf = 0;
    f.len = f.cap = 0;
    of_raw(&f, b.p, b.len);
    of_raw(&f, (const char *)q->a, q->need);
    CloseHandle(h);
}

/* the read's records: inline pixels for up to 64 pixels, else an md5 and a dump file */
static void rd_record(int ri)
{
    rdq *q = &g_rq[ri];
    unsigned npx = (unsigned)(q->w * q->h);
    if (q->frame < 0)
        return;
    if (npx <= 64 && q->need <= 1024) {
        unsigned char wm[129];
        unsigned i, nb = (q->need + 7u) / 8u;
        memset(wm, 0, sizeof wm);
        for (i = 0; i < q->need; i++) {
            int wr = q->b ? (q->a[i] == q->b[i]) : (q->a[i] != 0xa5);
            if (wr)
                wm[i >> 3] |= (unsigned char)(1u << (i & 7u));
        }
        rec("px", "label=%s frame=%i rect=%r fmt=%e type=%e align=%i bytes=%u need=%u over=%u "
            "err=%x v=%H wm=%H", q->label, q->frame, q->x, q->y, q->w, q->h, q->fmt, q->type,
            q->align, q->written, q->need, q->over, q->err, q->a, q->need, wm, nb);
    } else {
        unsigned char d[16];
        char path[MAX_PATH + 64], name[160];
        pf_buf b;
        pf_md5 m;
        pf_md5_init(&m);
        pf_md5_update(&m, q->a, q->need);
        pf_md5_final(&m, d);
        name[0] = 0;
        if (o_dump) {
            g_dumpk++;
            pf_init(&b, name, sizeof name);
            pf_s(&b, out_base());
            pf_ch(&b, '_');
            pf_s(&b, g_case ? g_case->id : "none");
            pf_ch(&b, '_');
            pf_u(&b, (unsigned)g_dumpk);
            pf_s(&b, ".raw");
            pf_init(&b, path, sizeof path);
            pf_s(&b, o_out);
            pf_ch(&b, '_');
            pf_s(&b, g_case ? g_case->id : "none");
            pf_ch(&b, '_');
            pf_u(&b, (unsigned)g_dumpk);
            pf_s(&b, ".raw");
            dump_file(q, path);
        }
        rec("dump", "label=%s frame=%i rect=%r fmt=%e type=%e align=%i bytes=%u need=%u over=%u "
            "err=%x md5=%m file=%s", q->label, q->frame, q->x, q->y, q->w, q->h, q->fmt, q->type,
            q->align, q->written, q->need, q->over, q->err, d, name[0] ? name : "none");
    }
}

/* run every queued read now and record it (a case that reads without ending a frame) */
static void rd_run(void)
{
    int i;
    for (i = 0; i < g_nrq; i++)
        if (g_rq[i].frame < 0)
            rd_exec(&g_rq[i]);
    for (i = 0; i < g_nrq; i++)
        rd_record(i);
    g_nrq = 0;
}

/* pixel (x, y), window coordinates, of read ri (rows bottom-up as OpenGL returns them) */
static unsigned char *pxp(int ri, int x, int y)
{
    rdq *q = &g_rq[ri];
    if (x < q->x || y < q->y || x >= q->x + q->w || y >= q->y + q->h) {
        g_pxout++;
        return g_outside;
    }
    return q->a + (unsigned)(y - q->y) * q->stride + (unsigned)((x - q->x) * q->bpp);
}

static const char *const g_cnames[8] = { "black", "red", "green", "yellow", "blue", "magenta",
                                         "cyan", "white" };

static int cidx(const unsigned char *p)
{
    return (p[0] >= 128) | ((p[1] >= 128) << 1) | ((p[2] >= 128) << 2);
}

static const char *cname(const unsigned char *p)
{
    return g_cnames[cidx(p)];
}

static char ccode(const unsigned char *p)
{
    return "krgybmcw"[cidx(p)];
}

/* are the w x h pixels at (x, y) all equal */
static int blk_uniform(int ri, int x, int y, int w, int h)
{
    const unsigned char *p0 = pxp(ri, x, y);
    int i, j;
    for (j = 0; j < h; j++)
        for (i = 0; i < w; i++) {
            const unsigned char *p = pxp(ri, x + i, y + j);
            if (p[0] != p0[0] || p[1] != p0[1] || p[2] != p0[2])
                return 0;
        }
    return 1;
}

/* ---- frames ---- */

static void swap(void)
{
    BOOL ok = P_wglSwapBuffers(g_hdc);
    g_swaps++;
    if (!ok)
        rec("err", "what=swap n=%i gle=%u", g_swaps, (unsigned)GetLastError());
    pump();
}

/*
 * The frame tag: a black box over x in [W-144, W), y in [H-16, H) (window coordinates, y
 * up), with 18 cells of 8 x 8 pixels at y in [H-12, H-4). Cells 0 and 17 are always white;
 * cells 1-16 hold the frame number, most significant bit first, white for 1. Cases keep out
 * of the box.
 */
static void tag_draw(int n)
{
    int j;
    float x0 = (float)(gw - 144);
    st_reset_x(0);
    P_glShadeModel(GL_FLAT);
    col3(0.0f, 0.0f, 0.0f);
    quad(x0, (float)(gh - 16), (float)gw, (float)gh);
    col3(1.0f, 1.0f, 1.0f);
    for (j = 0; j < 18; j++) {
        int on = (j == 0 || j == 17) ? 1 : (n >> (16 - j)) & 1;
        if (on)
            quad(x0 + 8.0f * (float)j, (float)(gh - 12), x0 + 8.0f * (float)j + 8.0f,
                 (float)(gh - 4));
    }
}

/* read the tag back: the frame number, -1 if a marker cell is not white, -2 if unclear */
static int tag_read(void)
{
    static unsigned char t[144 * 3 + 64];
    int j, v = 0;
    memset(t, 0, sizeof t);
    P_glReadPixels(gw - 144, gh - 8, 144, 1, GL_RGB, GL_UNSIGNED_BYTE, t);
    P_glGetError();
    for (j = 0; j < 18; j++) {
        const unsigned char *p = t + (8 * j + 4) * 3;
        int on = p[0] >= 128 && p[1] >= 128 && p[2] >= 128;
        int off = p[0] < 128 && p[1] < 128 && p[2] < 128;
        if (j == 0 || j == 17) {
            if (!on)
                return -1;
        } else if (on) {
            v |= 1 << (16 - j);
        } else if (!off) {
            return -2;
        }
    }
    return v;
}

/* a new frame: the base state, then a clear of colour and depth with the depth test on */
static void fr_begin3(float r, float g, float b)
{
    g_nrq = 0;
    g_far.used = 0;
    st_reset();
    P_glClearColor(r, g, b, 0.0f);
    P_glEnable(GL_DEPTH_TEST);
    P_glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    P_glDisable(GL_DEPTH_TEST);
}

static void fr_begin(void)
{
    fr_begin3(0.0f, 0.0f, 0.0f);
}

/* the tag, the queued reads, the swap, the records; in front mode the reads follow the swap */
static int fr_end(void)
{
    int n = ++g_frame, tag, tries = 0, i;
    tag_draw(n);
    if (g_rm == 0) {
        for (i = 0; i < g_nrq; i++)
            rd_exec(&g_rq[i]);
        tag = tag_read();
        swap();
    } else {
        swap();
        P_glFinish();
        Sleep((DWORD)o_pause);
        tag = tag_read();
        while (tag != n && tries < 3) {
            Sleep((DWORD)o_pause);
            tag = tag_read();
            tries++;
        }
        for (i = 0; i < g_nrq; i++)
            rd_exec(&g_rq[i]);
    }
    g_lasttag = tag;
    mark("frame", "n=%i swaps=%i tag=%i tries=%i mode=%s", n, g_swaps, tag, tries,
         g_rm ? "front" : "back");
    for (i = 0; i < g_nrq; i++)
        rd_record(i);
    g_nrq = 0;
    return n;
}

/* ---- results helpers ---- */

static GLenum drain_err(unsigned *list, int cap, int *n)
{
    GLenum e, first = 0;
    *n = 0;
    while (*n < cap && (e = P_glGetError()) != GL_NO_ERROR) {
        if (!*n)
            first = e;
        list[(*n)++] = e;
    }
    return first;
}

/* the current OpenGL error, recorded with a label */
static void chk(const char *at)
{
    GLenum e = P_glGetError();
    if (e != GL_NO_ERROR)
        rec("err", "at=%s e=%x", at, e);
}

/* ---- textures ---- */

static GLuint g_texs[96];
static int g_ntex;

static void tex_bind(GLuint id)
{
    int i;
    P_glBindTexture(GL_TEXTURE_2D, id);
    for (i = 0; i < g_ntex; i++)
        if (g_texs[i] == id)
            return;
    if (g_ntex < 96)
        g_texs[g_ntex++] = id;
}

/* the bytes OpenGL reads for a w x h image: rows padded to the unpack alignment (the probe
 * leaves it at 4), the last row unpadded */
static unsigned img_bytes(int w, int h, int bpp)
{
    unsigned rowb = (unsigned)(w * bpp), stride = (rowb + 3u) & ~3u;
    return h > 0 ? stride * (unsigned)(h - 1) + rowb : 0;
}

static void tex_img(GLuint id, int lvl, GLint ifmt, int w, int h, GLenum fmt, const void *data,
                    int bpp)
{
    GLenum e;
    tex_bind(id);
    P_glTexImage2D(GL_TEXTURE_2D, lvl, ifmt, w, h, 0, fmt, GL_UNSIGNED_BYTE, data);
    e = P_glGetError();
    rec("tex", "id=%u level=%i ifmt=%x w=%i h=%i fmt=%e md5=%M err=%x", id, lvl, (unsigned)ifmt,
        w, h, fmt, data, img_bytes(w, h, bpp), e);
}

static void tex_sub(GLuint id, int lvl, int x, int y, int w, int h, GLenum fmt, const void *data,
                    int bpp)
{
    GLenum e;
    tex_bind(id);
    P_glTexSubImage2D(GL_TEXTURE_2D, lvl, x, y, w, h, fmt, GL_UNSIGNED_BYTE, data);
    e = P_glGetError();
    rec("texsub", "id=%u level=%i rect=%r fmt=%e md5=%M err=%x", id, lvl, x, y, w, h, fmt, data,
        img_bytes(w, h, bpp), e);
}

static void tex_par(GLenum minf, GLenum magf, GLenum ws, GLenum wt)
{
    P_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, (GLfloat)minf);
    P_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, (GLfloat)magf);
    P_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, (GLfloat)ws);
    P_glTexParameterf(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, (GLfloat)wt);
}

static void tex_cleanup(void)
{
    if (g_ntex && have(I_glDeleteTextures))
        P_glDeleteTextures(g_ntex, g_texs);
    g_ntex = 0;
}

/* 5- and 6-bit codes expanded to 8 bits by replication: both truncation and rounding of the
 * result back to 5 or 6 bits give the code again */
static int rep5(int c)
{
    return (c << 3) | (c >> 2);
}

static int rep6(int c)
{
    return (c << 2) | (c >> 4);
}

static int rep4(int c)
{
    return (c << 4) | c;
}

/* ---- the case runner ---- */

static void fatal(const char *what, unsigned v)
{
    rec("err", "what=fatal reason=%s v=%u case=%s", what, v, g_case ? g_case->id : "none");
    if (g_case)
        rec("end", "id=%s status=fatal", g_case->id);
    out_flush();
    ExitProcess(5);
}

static void run_one(const pcase *c)
{
    unsigned errs[8], cw0, cw1, t0, ms;
    char miss[1024], refu[1024];
    int nerr, i, f0;
    const char *status;
    g_case = c;
    g_skipped = 0;
    g_dumpk = 0;
    g_pxout = 0;
    memset(g_miss, 0, sizeof g_miss);
    memset(g_refused, 0, sizeof g_refused);
    mark("case", "n=%i id=%s", (int)(c - g_cases) + 1, c->id);
    out_flush();
    g_car.used = 0;
    g_far.used = 0;
    g_nrq = 0;
    fpu_set(fpu_want());
    cw0 = fpu_get();
    f0 = g_frame + 1;
    t0 = GetTickCount();
    g_case_t0 = t0;
    g_in_case = 1;
    st_reset();
    drain_err(errs, 8, &nerr);
    if (nerr)
        rec("err", "at=case-start e=%X", errs, (unsigned)nerr);
    c->fn();
    g_in_case = 0;
    ms = GetTickCount() - t0;
    cw1 = fpu_get();
    tex_cleanup();
    drain_err(errs, 8, &nerr);
    miss[0] = 0;
    refu[0] = 0;
    for (i = 0; i < I_COUNT; i++) {
        if (g_miss[i])
            lst_add(miss, sizeof miss, g_fn[i].name);
        if (g_refused[i])
            lst_add(refu, sizeof refu, g_fn[i].name);
    }
    if (g_skipped == 2)
        status = "skip-m1";
    else if (g_skipped)
        status = "skip";
    else if (miss[0] || refu[0])
        status = "partial";
    else
        status = "ok";
    rec("end", "id=%s status=%s frames=%i,%i ms=%u fpucw=%x,%x errs=%X missing=%L refused=%L "
        "outside=%i", c->id, status, f0, g_frame, ms, cw0, cw1, errs, (unsigned)nerr, miss, refu,
        g_pxout);
    mark("endcase", "id=%s", c->id);
    out_flush();
    g_case = 0;
}

static void run_cases(void)
{
    int i, started = !o_from[0];
    for (i = 0; g_cases[i].id; i++) {
        const pcase *c = &g_cases[i];
        if (!started) {
            if (!s_eq(c->id, o_from))
                continue;
            started = 1;
        }
        if (o_only[0] && !list_has(o_only, c->id))
            continue;
        if (list_has(o_skip, c->id)) {
            rec("skipped", "id=%s why=option", c->id);
            continue;
        }
        if (c->risky && !o_risky && !(o_only[0] && list_has(o_only, c->id))) {
            rec("skipped", "id=%s why=risky", c->id);
            continue;
        }
        if (g_abort) {
            rec("skipped", "id=%s why=abort", c->id);
            continue;
        }
        run_one(c);
        pump();
    }
}

/* ---- crashes and hangs ---- */

static LONG WINAPI crash_filter(EXCEPTION_POINTERS *ep)
{
    MEMORY_BASIC_INFORMATION mbi;
    char mod[MAX_PATH];
    void *addr = ep->ExceptionRecord->ExceptionAddress;
    unsigned off = 0;
    const char *base = mod, *p;
    s_cpy(mod, "unknown", sizeof mod);
    if (VirtualQuery(addr, &mbi, sizeof mbi) && mbi.AllocationBase) {
        GetModuleFileNameA((HMODULE)mbi.AllocationBase, mod, sizeof mod);
        off = (unsigned)((const char *)addr - (const char *)mbi.AllocationBase);
    }
    for (p = mod; *p; p++)
        if (*p == '\\' || *p == '/')
            base = p + 1;
    g_in_case = 0;
    g_busy = 0;
    mark("crash", "case=%s code=%x addr=%p module=%q offset=%x in_call=%s seq=%u",
         g_case ? g_case->id : "none", (unsigned)ep->ExceptionRecord->ExceptionCode, addr, base,
         off, g_cur_gl >= 0 ? g_fn[g_cur_gl].name : "none", g_ncalls);
    if (g_case)
        rec("end", "id=%s status=crash", g_case->id);
    out_flush();
    if (!g_closing) {
        g_closing = 1;
        gl_close();
        out_flush();
    }
    TerminateProcess(GetCurrentProcess(), 3);
    return EXCEPTION_EXECUTE_HANDLER;
}

static DWORD WINAPI wd_thread(LPVOID unused)
{
    for (;;) {
        Sleep(1000);
        if (g_in_case && o_wd > 0 && GetTickCount() - g_case_t0 > (DWORD)o_wd * 1000u) {
            static char ln[512];
            pf_buf b;
            if (!g_busy) {
                of_flush(&g_res, 0);
                of_flush(&g_cal, 0);
            }
            pf_init(&b, ln, sizeof ln);
            pf_s(&b, "hang case=");
            pf_s(&b, g_case ? g_case->id : "none");
            pf_s(&b, " s=");
            pf_u(&b, (unsigned)o_wd);
            pf_s(&b, " in_call=");
            pf_s(&b, g_cur_gl >= 0 ? g_fn[g_cur_gl].name : "none");
            pf_s(&b, " seq=");
            pf_u(&b, g_ncalls);
            pf_s(&b, "\r\nend id=");
            pf_s(&b, g_case ? g_case->id : "none");
            pf_s(&b, " status=hang\r\n");
            of_raw(&g_res, b.p, b.len);
            FlushFileBuffers(g_res.h);
            TerminateProcess(GetCurrentProcess(), 4);
        }
    }
    return 0;
}

/* ---- the header ---- */

static void header(void)
{
    char exe[MAX_PATH];
    unsigned char d[16];
    unsigned size;
    int i;
    exe[0] = 0;
    GetModuleFileNameA(NULL, exe, sizeof exe);
    rec("MGLPROBE", "1");
    if (file_md5(exe, d, &size))
        rec("probe", "version=%s exe=%q size=%u md5=%m cmdline=%q", PROBE_VERSION, exe, size, d,
            g_cmdline);
    else
        rec("probe", "version=%s exe=%q size=0 md5=none cmdline=%q", PROBE_VERSION, exe,
            g_cmdline);
    rec("opt", "dll=%q out=%q w=%i h=%i windowed=%i cds=%i pfd=%i fpu=%i calls=%i dump=%i "
        "sentinel=%i readmode=%i pause=%i m1=%i risky=%i watchdog=%i only=%q skip=%q from=%q",
        o_dll, o_out, gw, gh, o_windowed, o_cds, o_pfd, o_fpu, o_calls, o_dump, o_sentinel,
        o_readmode, o_pause, o_m1, o_risky, o_wd, o_only, o_skip, o_from);
    if (o_bad[0])
        rec("warn", "what=unknown-option v=%q", o_bad);
    for (i = 0; g_cases[i].id; i++)
        rec("casedef", "n=%i id=%s q=%L topics=%L risky=%i title=%q", i + 1, g_cases[i].id,
            g_cases[i].qs, g_cases[i].topics, g_cases[i].risky, g_cases[i].title);
    rec("fpu", "start=%x", fpu_get());
}

static int out_open(void)
{
    char path[MAX_PATH + 16];
    s_cpy(path, o_out, sizeof path);
    s_cat(path, ".txt", sizeof path);
    g_res.h = open_w(path);
    if (g_res.h == INVALID_HANDLE_VALUE)
        return 0;
    if (o_calls && !o_list) {
        s_cpy(path, o_out, sizeof path);
        s_cat(path, "_calls.txt", sizeof path);
        g_cal.h = open_w(path);
        if (g_cal.h == INVALID_HANDLE_VALUE)
            o_calls = 0;
    }
    return 1;
}

#include "case_info.c"
#include "case_fb.c"
#include "case_tex.c"
#include "case_px.c"

void __cdecl probe_start(void)
{
    int rc = 0, i, n = 0;
    DWORD tid, t0;
    g_hinst = GetModuleHandleA(NULL);
    opt_parse();
    if (!out_open())
        ExitProcess(2);
    header();
    if (o_list) {
        rec("done", "listed=1");
        out_flush();
        CloseHandle(g_res.h);
        ExitProcess(0);
    }
    out_flush();
    SetUnhandledExceptionFilter(crash_filter);
    ar_init(&g_far);
    ar_init(&g_car);
    g_rm = o_readmode > 0 ? 1 : 0;
    if (o_wd > 0)
        CreateThread(NULL, 0, wd_thread, NULL, 0, &tid);
    t0 = GetTickCount();
    rc = gl_open();
    out_flush();
    if (rc == 0)
        run_cases();
    g_closing = 1;
    gl_close();
    for (i = 0; g_cases[i].id; i++)
        n++;
    rec("done", "rc=%i cases=%i frames=%i swaps=%i calls=%u ms=%u abort=%i", rc, n, g_frame,
        g_swaps, g_ncalls, GetTickCount() - t0, g_abort);
    out_flush();
    CloseHandle(g_res.h);
    if (g_cal.h != INVALID_HANDLE_VALUE)
        CloseHandle(g_cal.h);
    ExitProcess((UINT)rc);
}
