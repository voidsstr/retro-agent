/*
** rec_rt.h - the recording runtime that g2rec (Glide 2) and mglspy (OpenGL) share.
**
** Both tools are DLLs that sit in front of another DLL with the same exports. They log each
** call with its arguments and pass it on unchanged. This header holds everything that is not
** about Glide or OpenGL:
**   - the log file: buffered, size-capped, flushed at every buffer swap;
**   - number formatting (our own code: no C runtime, no FPU);
**   - MD5 (RFC 1321) of data the caller hands over, with an optional raw dump;
**   - the frame filter (<PREFIX>FRAMES) and the window bookkeeping;
**   - the x87 control word at entry, the calling thread, per-name call counts;
**   - the two environment views (the Win32 block and a loaded msvcrt's _environ).
** The log format is described in README.md next to this file.
**
** The generated <tool>.c (gen.py) defines RT_TOOL ("g2rec" or "mglspy": the header line and the
** default log name), RT_ENV(s) (the environment prefix pasted onto s, e.g. "G2REC_" s) and RT_N
** (the number of names), includes this header, then its tables, then rec_core.h (the entry and
** exit of every call), then the tool's hooks (g2rec_hooks.h, ../mglspy/mglspy_hooks.h), which
** define the tool_* functions declared below.
**
** Rules every function here keeps, because a recorder must not change what it records:
**   - no x87 instruction: a float is logged as its bits. The only x87 instruction in a
**     recorder DLL is the stubs' fnstcw (fake mode adds one flds), and build.sh fails on any
**     other;
**   - no C runtime (kernel32 and user32 only) and nothing the compiler could turn into a
**     memcpy or memset call (build.sh links with -nostdlib, so one would not link);
**   - DllMain does DisableThreadLibraryCalls at attach and the final flush at detach. The
**     log is opened at the first call, never in DllMain.
*/
#include <windows.h>

typedef unsigned int rt_u32;
typedef unsigned short rt_u16;
typedef unsigned char rt_u8;

/* call classes: which calls a frame filter keeps (README "What is logged when") */
enum { C_SETUP = 1, C_MISC, C_SWAP, C_STATE, C_TEX, C_DRAW, C_LFB, C_QUERY, C_ATTR };
/* how a stub reaches its target: TAIL jumps (the entry is logged); THROUGH calls and comes
   back, so the tool can log what came back (g2rec) or replace it (mglspy's
   wglGetProcAddress) */
enum { M_TAIL = 0, M_THROUGH = 1 };
/* argument types (gen.py emits these numbers; keep both lists in step) */
enum {
    T_I = 1, T_U, T_X, T_E, T_GE, T_B, T_U8, T_I8, T_U16, T_I16, T_F, T_D, T_P, T_H, T_A, T_S,
    T_FN, T_OUT, T_V, T_VN, T_IN, T_TI, T_ARR, T_PV, T_IMG, T_PFD, T_RAW, T_C
};
/* element types of T_ARR / T_PV */
enum { E_F = 1, E_D, E_I, E_U, E_S, E_US, E_B, E_UB };
/* what comes back */
enum { R_VOID = 0, R_I, R_U, R_X, R_B, R_F, R_P, R_A, R_U16, R_H, R_GE };

/* one row of the generated table. ty holds 3 bytes per argument: the type (T_*), then
   - T_ARR, T_PV: the element type (E_*);  T_VN: 1 + the index of its T_IN argument, or 0
   - T_ARR: the length (1-127), or 128 + the index of the argument that holds it;
     T_PV: 128 + the index of the pname argument; T_VN, T_IN: 128 + the index of the count */
typedef struct {
    const char *name;
    unsigned short pop;
    unsigned char cls, mode, nargs, ret;
    const unsigned char *ty;
} rt_fn;

/* ---- the tool's side (defined by g2rec_impl.c / mglspy_impl.c) ---------------------------- */
static void *tool_target(rt_u32 idx);
static int tool_class(rt_u32 idx, const rt_u32 *a);         /* the class this call has now */
static void tool_track(rt_u32 idx, const rt_u32 *a, rt_u32 cw); /* state the tool follows, every call */
static void tool_pre(rt_u32 idx, const rt_u32 *a);          /* continuation lines of a logged call */
static rt_u32 tool_post(rt_u32 idx, rt_u32 eax, const rt_u32 *a, rt_u32 edx, int logged);
static void tool_start(void);                               /* at the first call, log or no log */
static void tool_header(void);                              /* extra '#' lines */
static rt_u32 tool_pv_count(rt_u32 pname);                  /* T_PV: values a pname takes */

/* ---- state -------------------------------------------------------------------------------- */
static HINSTANCE rt_hinst;
static int rt_started;
static int rt_on;                   /* logging enabled and the file open */
static HANDLE rt_file = INVALID_HANDLE_VALUE;
static HANDLE rt_dumpf = INVALID_HANDLE_VALUE;
static rt_u32 rt_fsize;             /* bytes the log file holds (at open + written since) */
static rt_u32 rt_max = 256u << 20;  /* <PREFIX>MAX: the file never grows past this */
static rt_u32 rt_dump_off, rt_dump_max = 256u << 20;
static int rt_capped, rt_flush_each, rt_dump;
static int rt_outside = 1;          /* <PREFIX>OUTSIDE: 0 none, 1 state (default), 2 all */
static int rt_all_frames = 1;       /* no <PREFIX>FRAMES: every frame is in the window */
static int rt_bad_frames;
static rt_u32 rt_rlo[16], rt_rhi[16];
static int rt_nr;
static rt_u32 rt_frame = 1;         /* the frame the next call belongs to (swaps count from 1) */
static int rt_inwin;
static rt_u32 rt_session;
static rt_u32 rt_cw_logged = 0xffffffffu;
static rt_u32 rt_tid_logged;
static rt_u32 rt_calls_frame, rt_calls_total, rt_lines;
static rt_u32 rt_cw_val[8], rt_cw_cnt[8];
static rt_u32 rt_count[RT_N];
static char rt_logpath[MAX_PATH];
static char rt_logwant[MAX_PATH];   /* <PREFIX>LOG when it could not be opened (logged beside the DLL) */
static rt_u32 rt_open_err, rt_dump_err;
static int rt_dump_failed;
static char rt_frames_spec[128];

#define RT_DEPTH 8
static rt_u8 rt_pend[RT_DEPTH];
static rt_u32 rt_depth;

/* the line under construction, and the write buffer */
static char rt_line[4096];
static rt_u32 rt_ln;
static int rt_line_trunc;
static char rt_buf[32768];
static rt_u32 rt_bn;

static void rt_bytes_cpy(void *d, const void *s, rt_u32 n)
{
    volatile rt_u8 *dp = (volatile rt_u8 *)d;     /* volatile: never becomes a memcpy call */
    const rt_u8 *sp = (const rt_u8 *)s;
    while (n--)
        *dp++ = *sp++;
}
__attribute__((unused)) static void rt_bytes_zero(void *d, rt_u32 n)
{
    volatile rt_u8 *dp = (volatile rt_u8 *)d;
    while (n--)
        *dp++ = 0;
}
static rt_u32 rt_strlen(const char *s)
{
    rt_u32 n = 0;
    while (s[n])
        n++;
    return n;
}
static int rt_ieq_prefix(const char *s, const char *pre)   /* case-blind prefix test */
{
    for (; *pre; s++, pre++) {
        int x = *s, y = *pre;
        if (x >= 'a' && x <= 'z') x -= 32;
        if (y >= 'a' && y <= 'z') y -= 32;
        if (x != y) return 0;
    }
    return 1;
}
static int rt_ieq(const char *a, const char *b)
{
    return rt_ieq_prefix(a, b) && rt_strlen(a) == rt_strlen(b);
}

/* ---- the file ------------------------------------------------------------------------------ */
static void rt_flush(void)
{
    DWORD w;
    if (rt_bn && rt_file != INVALID_HANDLE_VALUE)
        WriteFile(rt_file, rt_buf, rt_bn, &w, NULL);
    rt_bn = 0;
}
static void rt_append(const char *p, rt_u32 n)
{
    if (rt_bn + n > sizeof rt_buf)
        rt_flush();
    if (n > sizeof rt_buf) {          /* cannot happen with a 4 KB line; stay safe anyway */
        DWORD w;
        WriteFile(rt_file, p, n, &w, NULL);
        return;
    }
    rt_bytes_cpy(rt_buf + rt_bn, p, n);
    rt_bn += n;
}

/* line building */
static void rt_c(char c)
{
    if (rt_ln < sizeof rt_line - 16)
        rt_line[rt_ln++] = c;
    else
        rt_line_trunc = 1;
}
static void rt_s(const char *s)
{
    while (*s)
        rt_c(*s++);
}
static void rt_u(rt_u32 v)
{
    char t[12];
    int n = 0;
    do
        t[n++] = (char)('0' + v % 10);
    while (v /= 10);
    while (n)
        rt_c(t[--n]);
}
static void rt_i(rt_u32 v)
{
    if (v & 0x80000000u) {
        rt_c('-');
        v = 0u - v;
    }
    rt_u(v);
}
static const char rt_hexd[] = "0123456789abcdef";
static void rt_xn(rt_u32 v, int digits)          /* exactly `digits` hex digits */
{
    int i;
    for (i = (digits - 1) * 4; i >= 0; i -= 4)
        rt_c(rt_hexd[(v >> i) & 15]);
}
static void rt_xc(rt_u32 v)                       /* hex, no leading zeros */
{
    int i = 28;
    while (i > 0 && !((v >> i) & 15))
        i -= 4;
    for (; i >= 0; i -= 4)
        rt_c(rt_hexd[(v >> i) & 15]);
}
static void rt_x(rt_u32 v)
{
    rt_s("0x");
    rt_xc(v);
}

/* Commit the line: CRLF, the cap, the buffer. A line that would pass the cap (minus room for
   the closing summary) stops the log with an @cap line; `force` lines (the summary) may use
   the reserve. */
#define RT_RESERVE 65536u
static void rt_commit_(int force)
{
    rt_u32 lim;
    if (rt_line_trunc) {
        rt_s(" +trunc");
        rt_line_trunc = 0;
    }
    rt_line[rt_ln++] = '\r';
    rt_line[rt_ln++] = '\n';
    if (!rt_on || rt_capped > 1) {
        rt_ln = 0;
        return;
    }
    lim = rt_max > RT_RESERVE ? rt_max - RT_RESERVE : rt_max / 2;
    if (!force && (rt_capped || rt_fsize + rt_ln > lim)) {
        if (!rt_capped) {
            char cap[96];
            int n = wsprintfA(cap, "@cap bytes=%u frame=%u\r\n", rt_fsize, rt_frame);
            rt_capped = 1;
            rt_append(cap, (rt_u32)n);
            rt_fsize += (rt_u32)n;
            rt_flush();
        }
        rt_ln = 0;
        return;
    }
    if (force && rt_fsize + rt_ln > rt_max) {
        rt_capped = 2;
        rt_ln = 0;
        return;
    }
    rt_append(rt_line, rt_ln);
    rt_fsize += rt_ln;
    rt_lines++;
    rt_ln = 0;
    if (rt_flush_each)
        rt_flush();
}
#define rt_commit() rt_commit_(0)

/* a '!!!' line: always written while the log is open, whatever the filter says */
static void rt_alarm(const char *what, const char *detail)
{
    if (!rt_on)
        return;
    rt_s("!!! ");
    rt_s(what);
    if (detail) {
        rt_c(' ');
        rt_s(detail);
    }
    rt_commit();
}

/* ---- MD5 (RFC 1321) ---------------------------------------------------------------------- */
typedef struct {
    rt_u32 h[4], nlo, nhi;
    rt_u8 b[64];
    rt_u32 bn;
} rt_md5;
static const rt_u32 rt_md5_k[64] = {
    0xd76aa478u, 0xe8c7b756u, 0x242070dbu, 0xc1bdceeeu, 0xf57c0fafu, 0x4787c62au, 0xa8304613u,
    0xfd469501u, 0x698098d8u, 0x8b44f7afu, 0xffff5bb1u, 0x895cd7beu, 0x6b901122u, 0xfd987193u,
    0xa679438eu, 0x49b40821u, 0xf61e2562u, 0xc040b340u, 0x265e5a51u, 0xe9b6c7aau, 0xd62f105du,
    0x02441453u, 0xd8a1e681u, 0xe7d3fbc8u, 0x21e1cde6u, 0xc33707d6u, 0xf4d50d87u, 0x455a14edu,
    0xa9e3e905u, 0xfcefa3f8u, 0x676f02d9u, 0x8d2a4c8au, 0xfffa3942u, 0x8771f681u, 0x6d9d6122u,
    0xfde5380cu, 0xa4beea44u, 0x4bdecfa9u, 0xf6bb4b60u, 0xbebfbc70u, 0x289b7ec6u, 0xeaa127fau,
    0xd4ef3085u, 0x04881d05u, 0xd9d4d039u, 0xe6db99e5u, 0x1fa27cf8u, 0xc4ac5665u, 0xf4292244u,
    0x432aff97u, 0xab9423a7u, 0xfc93a039u, 0x655b59c3u, 0x8f0ccc92u, 0xffeff47du, 0x85845dd1u,
    0x6fa87e4fu, 0xfe2ce6e0u, 0xa3014314u, 0x4e0811a1u, 0xf7537e82u, 0xbd3af235u, 0x2ad7d2bbu,
    0xeb86d391u,
};
static const rt_u8 rt_md5_r[16] = { 7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21 };

static void rt_md5_block(rt_md5 *m, const rt_u8 *p)
{
    rt_u32 w[16], a = m->h[0], b = m->h[1], c = m->h[2], d = m->h[3], f, g, t;
    int i;
    for (i = 0; i < 16; i++)
        w[i] = (rt_u32)p[4 * i] | (rt_u32)p[4 * i + 1] << 8 | (rt_u32)p[4 * i + 2] << 16 |
               (rt_u32)p[4 * i + 3] << 24;
    for (i = 0; i < 64; i++) {
        int s;
        if (i < 16) {
            f = (b & c) | (~b & d);
            g = (rt_u32)i;
        } else if (i < 32) {
            f = (d & b) | (~d & c);
            g = (rt_u32)(5 * i + 1) & 15;
        } else if (i < 48) {
            f = b ^ c ^ d;
            g = (rt_u32)(3 * i + 5) & 15;
        } else {
            f = c ^ (b | ~d);
            g = (rt_u32)(7 * i) & 15;
        }
        s = rt_md5_r[(i >> 4) * 4 + (i & 3)];
        t = a + f + rt_md5_k[i] + w[g];
        a = d;
        d = c;
        c = b;
        b = b + ((t << s) | (t >> (32 - s)));
    }
    m->h[0] += a;
    m->h[1] += b;
    m->h[2] += c;
    m->h[3] += d;
}
static void rt_md5_init(rt_md5 *m)
{
    m->h[0] = 0x67452301u;
    m->h[1] = 0xefcdab89u;
    m->h[2] = 0x98badcfeu;
    m->h[3] = 0x10325476u;
    m->nlo = m->nhi = m->bn = 0;
}
static void rt_md5_upd(rt_md5 *m, const rt_u8 *p, rt_u32 n)
{
    rt_u32 lo = m->nlo + n;
    if (lo < m->nlo)
        m->nhi++;
    m->nlo = lo;
    while (n) {
        if (m->bn == 0 && n >= 64) {
            rt_md5_block(m, p);
            p += 64;
            n -= 64;
            continue;
        }
        m->b[m->bn++] = *p++;
        n--;
        if (m->bn == 64) {
            rt_md5_block(m, m->b);
            m->bn = 0;
        }
    }
}
static void rt_md5_end(rt_md5 *m, rt_u8 out[16])
{
    rt_u32 lo = m->nlo << 3, hi = (m->nhi << 3) | (m->nlo >> 29), i;
    rt_u8 pad = 0x80, z = 0, len[8];
    rt_md5_upd(m, &pad, 1);
    while (m->bn != 56)
        rt_md5_upd(m, &z, 1);
    for (i = 0; i < 4; i++) {
        len[i] = (rt_u8)(lo >> (8 * i));
        len[4 + i] = (rt_u8)(hi >> (8 * i));
    }
    rt_md5_upd(m, len, 8);
    for (i = 0; i < 16; i++)
        out[i] = (rt_u8)(m->h[i >> 2] >> (8 * (i & 3)));
}

/* ---- hashed data: one '.md5' line, and the raw bytes into <log>.bin with <PREFIX>DUMP=1 ---- */
typedef struct {
    rt_md5 m;
    rt_u32 n, dump_at;
    int dumping;
} rt_hash;
static void rt_hash_begin(rt_hash *h)
{
    rt_md5_init(&h->m);
    h->n = 0;
    h->dump_at = rt_dump_off;
    h->dumping = rt_dump && rt_dumpf != INVALID_HANDLE_VALUE && !rt_capped;
}
static void rt_hash_upd(rt_hash *h, const void *p, rt_u32 n)
{
    rt_md5_upd(&h->m, (const rt_u8 *)p, n);
    h->n += n;
    if (h->dumping) {
        DWORD w;
        if (rt_dump_off + n > rt_dump_max) {
            h->dumping = 0;
            return;
        }
        WriteFile(rt_dumpf, p, n, &w, NULL);
        rt_dump_off += n;
    }
}
static void rt_hash_end(rt_hash *h, const char *note)    /* writes the '.md5' line */
{
    rt_u8 d[16];
    int i;
    rt_md5_end(&h->m, d);
    rt_s(".md5 ");
    for (i = 0; i < 16; i++)
        rt_xn(d[i], 2);
    rt_s(" n=");
    rt_u(h->n);
    if (note) {
        rt_c(' ');
        rt_s(note);
    }
    if (h->dumping) {
        rt_s(" dump=");
        rt_u(h->dump_at);
    }
    rt_commit();
}
static void rt_hash_line(const void *p, rt_u32 n, const char *note)
{
    rt_hash h;
    if (!p) {
        rt_s(".md5 null");
        rt_commit();
        return;
    }
    rt_hash_begin(&h);
    rt_hash_upd(&h, p, n);
    rt_hash_end(&h, note);
}
/* `rows` rows of `rowbytes` bytes, `stride` apart (negative: bottom-up): the md5 of the packed
   image */
static void rt_hash_rows(const void *p, rt_u32 rowbytes, rt_u32 rows, int stride, const char *note)
{
    rt_hash h;
    const rt_u8 *q = (const rt_u8 *)p;
    if (!p) {
        rt_s(".md5 null");
        rt_commit();
        return;
    }
    rt_hash_begin(&h);
    while (rows--) {
        rt_hash_upd(&h, q, rowbytes);
        q += stride;
    }
    rt_hash_end(&h, note);
}

/* ---- the environment -------------------------------------------------------------------- */
static DWORD rt_getenv(const char *suffix, char *out, DWORD size)
{
    char name[64];
    DWORD n = 0, i;
    const char *pre = RT_ENV("");
    for (i = 0; pre[i] && n < sizeof name - 1; i++)
        name[n++] = pre[i];
    for (i = 0; suffix[i] && n < sizeof name - 1; i++)
        name[n++] = suffix[i];
    name[n] = 0;
    out[0] = 0;
    n = GetEnvironmentVariableA(name, out, size);
    if (n >= size) {          /* too long: treat as absent, never half-read */
        out[0] = 0;
        return 0;
    }
    return n;
}
static int rt_parse_u(const char *s, rt_u32 *v)
{
    rt_u32 x = 0;
    int any = 0;
    while (*s == ' ')
        s++;
    while (*s >= '0' && *s <= '9') {
        if (x > 429496728u)
            return 0;
        x = x * 10 + (rt_u32)(*s++ - '0');
        any = 1;
    }
    while (*s == ' ')
        s++;
    if (!any || *s)
        return 0;
    *v = x;
    return 1;
}

/* "140-160,340-365": up to 16 inclusive ranges. "all" or empty: every frame; "none": no frame */
static int rt_parse_frames(const char *s)
{
    rt_nr = 0;
    if (!s[0] || rt_ieq(s, "all")) {
        rt_all_frames = 1;
        return 1;
    }
    rt_all_frames = 0;
    if (rt_ieq(s, "none"))
        return 1;
    while (*s) {
        rt_u32 lo = 0, hi;
        int any = 0;
        while (*s == ' ' || *s == ',')
            s++;
        if (!*s)
            break;
        while (*s >= '0' && *s <= '9') {
            lo = lo * 10 + (rt_u32)(*s++ - '0');
            any = 1;
            if (lo > 100000000u)
                return 0;
        }
        if (!any)
            return 0;
        hi = lo;
        if (*s == '-') {
            s++;
            hi = 0;
            any = 0;
            while (*s >= '0' && *s <= '9') {
                hi = hi * 10 + (rt_u32)(*s++ - '0');
                any = 1;
                if (hi > 100000000u)
                    return 0;
            }
            if (!any || hi < lo)
                return 0;
        }
        while (*s == ' ')
            s++;
        if (*s && *s != ',')
            return 0;
        if (rt_nr == 16)
            return 0;
        rt_rlo[rt_nr] = lo;
        rt_rhi[rt_nr] = hi;
        rt_nr++;
    }
    return rt_nr > 0;
}
static int rt_frame_in(rt_u32 f)
{
    int i;
    if (rt_all_frames)
        return 1;
    for (i = 0; i < rt_nr; i++)
        if (f >= rt_rlo[i] && f <= rt_rhi[i])
            return 1;
    return 0;
}

/* The environment as the game would see it, in two views. Q14 asks whether a MiniGL sets
   SST_DUALHEAD before it opens Glide, and how: SetEnvironmentVariableA changes the Win32
   block, a C runtime's _putenv changes that runtime's own copy (and msvcrt's also the block).
   A statically linked runtime's copy cannot be seen from outside; the README says so. */
static const char *const rt_env_prefix[] = { "SST", "FX_", "GLIDE", "3DFX", "MGL", "MESA", 0 };
static const char *const rt_env_named[] = { "SST_DUALHEAD", 0 };
static int rt_env_wanted(const char *kv)
{
    int i;
    for (i = 0; rt_env_prefix[i]; i++)
        if (rt_ieq_prefix(kv, rt_env_prefix[i]))
            return 1;
    return 0;
}
static void rt_env_kv(const char *view, const char *kv)
{
    rt_s("@env ");
    rt_s(view);
    rt_c(' ');
    rt_s(kv);
    rt_commit();
}
static void rt_env_dump(const char *why)
{
    static const char *const crts[] = { "msvcrt.dll", "msvcrt40.dll", "msvcrt20.dll", "crtdll.dll", 0 };
    char v[300], *blk;
    int i;
    if (!rt_on)
        return;
    rt_s("@env at ");
    rt_s(why);
    rt_commit();
    for (i = 0; rt_env_named[i]; i++) {
        DWORD n = GetEnvironmentVariableA(rt_env_named[i], v, sizeof v);
        rt_s("@env win32 get ");
        rt_s(rt_env_named[i]);
        rt_c('=');
        if (n && n < sizeof v)
            rt_s(v);
        else
            rt_s("(absent)");
        rt_commit();
    }
    blk = GetEnvironmentStringsA();
    if (blk) {
        const char *p = blk;
        while (*p) {
            if (rt_env_wanted(p))
                rt_env_kv("win32", p);
            p += rt_strlen(p) + 1;
        }
        FreeEnvironmentStringsA(blk);
    }
    for (i = 0; crts[i]; i++) {
        HMODULE h = GetModuleHandleA(crts[i]);
        char ***(__cdecl *penv)(void);
        char **(*pdata);
        char *(__cdecl *pget)(const char *);
        char **env = 0;
        int k;
        if (!h)
            continue;
        penv = (char ***(__cdecl *)(void))(void *)GetProcAddress(h, "__p__environ");
        pdata = (char ***)GetProcAddress(h, "_environ");
        pget = (char *(__cdecl *)(const char *))(void *)GetProcAddress(h, "getenv");
        if (penv)
            env = *penv();
        else if (pdata)
            env = *pdata;
        rt_s("@env crt ");
        rt_s(crts[i]);
        rt_s(env ? " loaded" : " loaded, no _environ export");
        rt_commit();
        if (pget)
            for (k = 0; rt_env_named[k]; k++) {
                const char *val = pget(rt_env_named[k]);
                rt_s("@env crt:");
                rt_s(crts[i]);
                rt_s(" getenv ");
                rt_s(rt_env_named[k]);
                rt_c('=');
                rt_s(val ? val : "(absent)");
                rt_commit();
            }
        if (env)
            for (k = 0; env[k] && k < 4096; k++)
                if (rt_env_wanted(env[k])) {
                    rt_s("@env crt:");
                    rt_s(crts[i]);
                    rt_c(' ');
                    rt_s(env[k]);
                    rt_commit();
                }
    }
}

/* ---- start, frames, end ----------------------------------------------------------------- */
static void rt_window_edge(int was)
{
    if (!rt_on)
        return;
    if (!was && rt_inwin) {
        rt_s("@window ");
        rt_u(rt_frame);
        rt_commit();
    } else if (was && !rt_inwin) {
        rt_s("@window-end ");
        rt_u(rt_frame - 1);
        rt_commit();
    }
}

static void rt_copy(char *dst, const char *src, rt_u32 size)
{
    rt_u32 i;
    for (i = 0; src[i] && i < size - 1; i++)
        dst[i] = src[i];
    dst[i] = 0;
}

/* the default log: <tool>.log in the folder this DLL was loaded from */
static void rt_default_log(char *v)
{
    DWORD k = GetModuleFileNameA(rt_hinst, v, MAX_PATH - 16);
    const char *t = RT_TOOL ".log";
    while (k && v[k - 1] != '\\' && v[k - 1] != '/' && v[k - 1] != ':')
        k--;
    while (*t)
        v[k++] = *t++;
    v[k] = 0;
}

static void rt_start(void)
{
    char v[MAX_PATH], line[MAX_PATH + 128];
    rt_u32 u;
    int n, given;
    LARGE_INTEGER qf;
    rt_started = 1;

    /* which load of this DLL in this process: the counter lives in the process environment,
       which outlives the DLL across a FreeLibrary/LoadLibrary (a vid_restart) */
    rt_session = 1;
    if (rt_getenv("SESSION", v, sizeof v) && rt_parse_u(v, &u) && u < 100000)
        rt_session = u + 1;
    {
        char name[64], num[16];
        const char *pre = RT_ENV("SESSION");
        int i;
        for (i = 0; pre[i] && i < 63; i++)
            name[i] = pre[i];
        name[i] = 0;
        wsprintfA(num, "%u", rt_session);
        SetEnvironmentVariableA(name, num);
    }

    if (rt_getenv("MAX", v, sizeof v)) {
        if (rt_parse_u(v, &u) && u >= 4096)
            rt_max = u;
        else
            rt_bad_frames |= 2;        /* reported once the file is open */
    }
    if (rt_getenv("OUTSIDE", v, sizeof v)) {
        if (rt_ieq(v, "none"))
            rt_outside = 0;
        else if (rt_ieq(v, "all"))
            rt_outside = 2;
        else if (rt_ieq(v, "state"))
            rt_outside = 1;
        else
            rt_bad_frames |= 4;
    }
    rt_frames_spec[0] = 0;
    if (rt_getenv("FRAMES", v, sizeof v)) {
        rt_u32 i;
        for (i = 0; v[i] && i < sizeof rt_frames_spec - 1; i++)
            rt_frames_spec[i] = v[i];
        rt_frames_spec[i] = 0;
        if (!rt_parse_frames(v)) {
            rt_all_frames = 0;         /* a bad list logs NO window: never silently all */
            rt_nr = 0;
            rt_bad_frames |= 1;
        }
    }
    rt_flush_each = rt_getenv("FLUSH", v, sizeof v) && v[0] == '1';
    rt_dump = rt_getenv("DUMP", v, sizeof v) && v[0] == '1';
    if (rt_getenv("DUMP_MAX", v, sizeof v) && rt_parse_u(v, &u))
        rt_dump_max = u;

    rt_on = 0;
    given = rt_getenv("LOG", v, sizeof v) && v[0];
    if (!given)
        rt_default_log(v);
    if (!(rt_ieq(v, "off") || rt_ieq(v, "0") || rt_ieq(v, "none"))) {
        DWORD disp = rt_getenv("FRESH", line, sizeof line) && line[0] == '1' && rt_session == 1
                     ? CREATE_ALWAYS : OPEN_ALWAYS;
        rt_copy(rt_logpath, v, sizeof rt_logpath);
        rt_file = CreateFileA(rt_logpath, GENERIC_WRITE, FILE_SHARE_READ, NULL, disp,
                              FILE_ATTRIBUTE_NORMAL, NULL);
        if (rt_file == INVALID_HANDLE_VALUE && given) {
            /* the path asked for cannot be opened (a folder that does not exist, a read-only or
               full disk): log beside the DLL instead, and say so in that log - never no log and
               no word about it */
            rt_open_err = (rt_u32)GetLastError();
            rt_copy(rt_logwant, rt_logpath, sizeof rt_logwant);
            rt_default_log(v);
            if (!rt_ieq(v, rt_logwant)) {
                rt_copy(rt_logpath, v, sizeof rt_logpath);
                rt_file = CreateFileA(rt_logpath, GENERIC_WRITE, FILE_SHARE_READ, NULL, disp,
                                      FILE_ATTRIBUTE_NORMAL, NULL);
            }
        }
        if (rt_file != INVALID_HANDLE_VALUE) {
            DWORD pos = SetFilePointer(rt_file, 0, NULL, FILE_END);
            rt_fsize = pos == 0xffffffffu ? 0 : pos;
            rt_on = 1;
            if (rt_fsize >= rt_max)
                rt_capped = 2;         /* the file is already full: write nothing */
        }
        if (rt_on && rt_dump) {
            n = wsprintfA(line, "%s.bin", rt_logpath);
            rt_dumpf = CreateFileA(line, GENERIC_WRITE, FILE_SHARE_READ, NULL, OPEN_ALWAYS,
                                   FILE_ATTRIBUTE_NORMAL, NULL);
            if (rt_dumpf != INVALID_HANDLE_VALUE) {
                DWORD pos = SetFilePointer(rt_dumpf, 0, NULL, FILE_END);
                rt_dump_off = pos == 0xffffffffu ? 0 : pos;
            } else {
                rt_dump_failed = 1;
                rt_dump_err = (rt_u32)GetLastError();
            }
        }
    }

    rt_inwin = rt_frame_in(rt_frame);
    tool_start();
    if (!rt_on)
        return;

    QueryPerformanceFrequency(&qf);
    rt_s("# " RT_TOOL " 1 session=");
    rt_u(rt_session);
    rt_s(" pid=");
    rt_u((rt_u32)GetCurrentProcessId());
    rt_s(" tick=");
    rt_u((rt_u32)GetTickCount());
    rt_s(" qpf=");
    rt_xn((rt_u32)qf.HighPart, 8);
    rt_xn((rt_u32)qf.LowPart, 8);
    rt_commit();
    n = (int)GetModuleFileNameA(NULL, v, sizeof v);
    rt_s("# exe ");
    rt_s(n > 0 ? v : "?");
    rt_commit();
    n = (int)GetModuleFileNameA(rt_hinst, v, sizeof v);
    rt_s("# dll ");
    rt_s(n > 0 ? v : "?");
    rt_commit();
    rt_s("# log ");
    rt_s(rt_logpath);
    rt_s(" max=");
    rt_u(rt_max);
    rt_s(" frames=");
    rt_s(rt_frames_spec[0] ? rt_frames_spec : "all");
    rt_s(" outside=");
    rt_s(rt_outside == 0 ? "none" : rt_outside == 2 ? "all" : "state");
    rt_s(" dump=");
    rt_u((rt_u32)rt_dump);
    rt_s(" flush=");
    rt_u((rt_u32)rt_flush_each);
    rt_commit();
    tool_header();
    if (rt_bad_frames & 1)
        rt_alarm(RT_ENV("FRAMES"), "is not a frame list (a-b,c,...; 16 ranges at most) - NO frame window is logged");
    if (rt_bad_frames & 2)
        rt_alarm(RT_ENV("MAX"), "is not a byte count of 4096 or more - the default cap applies");
    if (rt_bad_frames & 4)
        rt_alarm(RT_ENV("OUTSIDE"), "is not none, state or all - state applies");
    if (rt_logwant[0]) {
        rt_s("!!! " RT_ENV("LOG") " ");
        rt_s(rt_logwant);
        rt_s(" could not be opened (error ");
        rt_u(rt_open_err);
        rt_s(") - this log is beside the DLL instead");
        rt_commit();
    }
    if (rt_dump_failed) {
        rt_s("!!! " RT_ENV("DUMP") " ");
        rt_s(rt_logpath);
        rt_s(".bin could not be opened (error ");
        rt_u(rt_dump_err);
        rt_s(") - NO raw dump: no .md5 line carries dump=");
        rt_commit();
    }
    if (rt_inwin)
        rt_window_edge(0);
}

static void rt_frame_advance(void)
{
    int was = rt_inwin;
    rt_frame++;
    rt_calls_frame = 0;
    rt_inwin = rt_frame_in(rt_frame);
    rt_window_edge(was);
}

static void rt_cw_note(rt_u32 cw)
{
    int i;
    for (i = 0; i < 8; i++) {
        if (rt_cw_cnt[i] && rt_cw_val[i] == cw) {
            rt_cw_cnt[i]++;
            return;
        }
        if (!rt_cw_cnt[i]) {
            rt_cw_val[i] = cw;
            rt_cw_cnt[i] = 1;
            return;
        }
    }
}

/* ---- argument printing -------------------------------------------------------------------- */
static void rt_f(rt_u32 bits)
{
    rt_s("f:");
    rt_xn(bits, 8);
}
static void rt_str(const char *s)
{
    int n = 0;
    if (!s) {
        rt_s("s:null");
        return;
    }
    rt_s("s:\"");
    for (; *s && n < 200; s++, n++) {
        rt_u8 ch = (rt_u8)*s;
        if (ch == '"' || ch == '\\') {
            rt_c('\\');
            rt_c((char)ch);
        } else if (ch < 32 || ch > 126) {
            rt_s("\\x");
            rt_xn(ch, 2);
        } else {
            rt_c((char)ch);
        }
    }
    if (*s)
        rt_s("...");
    rt_c('"');
}
/* a Glide 2 vertex: 15 floats (x y z r g b ooz a oow, then s/t/oow for TMU 0 and 1) */
static void rt_vertex_line(const rt_u32 *v)
{
    int i;
    rt_s(".v");
    if (!v) {
        rt_s(" null");
        rt_commit();
        return;
    }
    for (i = 0; i < 15; i++) {
        rt_c(' ');
        rt_xc(v[i]);
    }
    rt_commit();
}
static rt_u32 rt_elem_size(int e)
{
    return e == E_D ? 8 : (e == E_S || e == E_US) ? 2 : (e == E_B || e == E_UB) ? 1 : 4;
}
static void rt_elem(const rt_u8 *p, int e)
{
    switch (e) {
    case E_F: rt_xn((rt_u32)p[0] | (rt_u32)p[1] << 8 | (rt_u32)p[2] << 16 | (rt_u32)p[3] << 24, 8); break;
    case E_D:
        rt_xn((rt_u32)p[4] | (rt_u32)p[5] << 8 | (rt_u32)p[6] << 16 | (rt_u32)p[7] << 24, 8);
        rt_xn((rt_u32)p[0] | (rt_u32)p[1] << 8 | (rt_u32)p[2] << 16 | (rt_u32)p[3] << 24, 8);
        break;
    case E_I: rt_i((rt_u32)p[0] | (rt_u32)p[1] << 8 | (rt_u32)p[2] << 16 | (rt_u32)p[3] << 24); break;
    case E_U: rt_u((rt_u32)p[0] | (rt_u32)p[1] << 8 | (rt_u32)p[2] << 16 | (rt_u32)p[3] << 24); break;
    case E_S: rt_i((rt_u32)(int)(short)((rt_u32)p[0] | (rt_u32)p[1] << 8)); break;
    case E_US: rt_u((rt_u32)p[0] | (rt_u32)p[1] << 8); break;
    case E_B: rt_i((rt_u32)(int)(signed char)p[0]); break;
    default: rt_u(p[0]); break;
    }
}
/* an array argument: inline up to 16 values, else an md5 continuation line */
#define RT_INLINE_MAX 16
static int rt_arr_inline(const void *p, int e, rt_u32 n)
{
    rt_u32 i, sz = rt_elem_size(e);
    if (!p) {
        rt_s("null");
        return 0;
    }
    if (n > RT_INLINE_MAX) {
        rt_c('[');
        rt_u(n);
        rt_c(']');
        return 1;               /* the caller writes the md5 line */
    }
    rt_c('[');
    for (i = 0; i < n; i++) {
        if (i)
            rt_c(',');
        rt_elem((const rt_u8 *)p + i * sz, e);
    }
    rt_c(']');
    return 0;
}
