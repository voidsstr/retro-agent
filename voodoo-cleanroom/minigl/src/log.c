/* SPDX-License-Identifier: MIT */
/*
 * log.c - the log file, its cap, the STUB and UNSUPPORTED lines, the switches and the
 * counters (WP0). Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * The log (plan sections 4.3, 4.12, 6.5):
 *  - It opens at its first line, never in DllMain's attach. The path is MGLX_LOG, or
 *    mglx.log beside the DLL; MGLX_LOG=off writes nothing.
 *  - The first line of every load is  mglx 0.1.N <git> <date> personality=<p> exe=<name>.
 *    v2run checks it against the version string in the staged file.
 *  - A load APPENDS: Quake II's vid_restart unloads and reloads the DLL, and the second load
 *    must not erase what the first one logged. A log that is (nearly) full when a load
 *    opens it is started again, so a game played every day keeps a working log. A runner
 *    deletes the log before a run that it judges.
 *  - MGLX_LOG_MAX (262144) caps the file. The last 8 KB (half the cap when it is under
 *    16 KB) are kept for "!!!" lines and the summary; when ordinary lines reach that
 *    reserve, one "!!! log truncated" line says so and later ordinary lines are dropped.
 *    The last LOG_TAIL bytes are kept for one "!!! log full" line, written when even a
 *    "!!!" line no longer fits: a log that lost lines always ends by saying so.
 *  - One line per mgl_log call, written at once with WriteFile; a "!!!" line is also
 *    flushed to disk, and the summary once at its end. No module logs per frame.
 *  - mgl_stub, mgl_unsupported and mgl_nocontext log the first event of each kind and
 *    count all of them; the summary lists every one with its count, in the same "!!!"
 *    form, so a cap can never hide a stub that was called. Under MGLX_STRICT=1 the first
 *    such event ends the process with exit code 3, after the summary.
 *
 * The formatter is our own (no C runtime, and wsprintfA stops at 1024 characters): the
 * language of wsprintfA without its quirks, see mgl.h. Floats go through mgl_ftoa.
 *
 * Host builds (tests/native include this file and mem.c) send lines to mgl_host_sink and
 * read the switches through mgl_host_getenv; the cap and the summary work the same.
 */
#ifdef _WIN32
#  define MGL_WIN32_GLUE
#endif
#include "mgl.h"

#ifndef _WIN32
#  include <stdlib.h>
#endif

#ifndef MGLX_VERSION
#  define MGLX_VERSION "mglx 0.1.0"
#endif
#ifndef MGLX_GIT
#  define MGLX_GIT "nogit"
#endif
#ifndef MGLX_DATE
#  define MGLX_DATE "nodate"
#endif

const char  mgl_version[] = MGLX_VERSION;
MglSwitches mgl_sw;
MglStats    mgl_stats;
MglProc     mgl_proc;

#ifndef _WIN32
static const char *host_getenv(const char *name)
{
    return getenv(name);
}
static void host_exit(int code)
{
    exit(code);
}
void (*mgl_host_sink)(const char *line, int len);
void (*mgl_host_exit)(int code) = host_exit;
const char *(*mgl_host_getenv)(const char *name) = host_getenv;
/* the generated out/stubs.c defines this in the DLL */
__attribute__((__weak__)) const char mgl_build_mode[] = "";
#endif

/* ======================================================================================
 * The formatter
 * ====================================================================================== */
typedef struct {
    char *dst;
    int   cap;
    int   n;      /* characters written, excluding the terminator */
} Fmt;

static void fmt_put(Fmt *f, char ch)
{
    if (f->n < f->cap - 1)
        f->dst[f->n++] = ch;
}

static void fmt_pad(Fmt *f, char ch, int count)
{
    for (; count > 0; count--)
        fmt_put(f, ch);
}

/* one integer conversion: digits of v in base 10 or 16, with sign, prefix, precision and
 * width as C's printf does them */
static void fmt_int(Fmt *f, FxU32 v, int neg, int base, int upper, const char *prefix,
                    int left, int zero, int width, int prec)
{
    char digits[16];
    int nd = 0, len, plen = mgl_strlen(prefix), zeros;
    const char *set = upper ? "0123456789ABCDEF" : "0123456789abcdef";
    if (!(v == 0 && prec == 0)) {
        do {
            digits[nd++] = set[v % (FxU32)base];
            v /= (FxU32)base;
        } while (v);
    }
    zeros = prec > nd ? prec - nd : 0;
    len = (neg ? 1 : 0) + plen + zeros + nd;
    if (prec < 0 && zero && !left && width > len) {
        zeros += width - len;
        len = width;
    }
    if (!left)
        fmt_pad(f, ' ', width - len);
    if (neg)
        fmt_put(f, '-');
    for (; *prefix; prefix++)
        fmt_put(f, *prefix);
    fmt_pad(f, '0', zeros);
    while (nd)
        fmt_put(f, digits[--nd]);
    if (left)
        fmt_pad(f, ' ', width - len);
}

int mgl_vfmt(char *dst, int cap, const char *fmt, va_list ap)
{
    Fmt f;
    f.dst = dst;
    f.cap = cap;
    f.n = 0;
    if (cap <= 0)
        return 0;
    if (!fmt)
        fmt = "(null format)";
    while (*fmt) {
        int left = 0, zero = 0, alt = 0, width = 0, prec = -1;
        char conv;
        if (*fmt != '%') {
            fmt_put(&f, *fmt++);
            continue;
        }
        fmt++;
        for (;; fmt++) {
            if (*fmt == '-')
                left = 1;
            else if (*fmt == '0')
                zero = 1;
            else if (*fmt == '#')
                alt = 1;
            else
                break;
        }
        if (*fmt == '*') {
            width = va_arg(ap, int);
            if (width < 0) {
                left = 1;
                width = -width;
            }
            fmt++;
        } else {
            while (*fmt >= '0' && *fmt <= '9')
                width = width * 10 + (*fmt++ - '0');
        }
        if (*fmt == '.') {
            fmt++;
            prec = 0;
            if (*fmt == '*') {
                prec = va_arg(ap, int);
                fmt++;
            } else {
                while (*fmt >= '0' && *fmt <= '9')
                    prec = prec * 10 + (*fmt++ - '0');
            }
        }
        while (*fmt == 'l' || *fmt == 'h')   /* sizes are ignored, as in wsprintfA */
            fmt++;
        conv = *fmt;
        if (!conv)
            break;
        fmt++;
        switch (conv) {
        case 'd':
        case 'i': {
            int v = va_arg(ap, int);
            FxU32 u = v < 0 ? 0u - (FxU32)v : (FxU32)v;
            fmt_int(&f, u, v < 0, 10, 0, "", left, zero, width, prec);
            break;
        }
        case 'u':
            fmt_int(&f, va_arg(ap, unsigned int), 0, 10, 0, "", left, zero, width, prec);
            break;
        case 'x':
        case 'X': {
            FxU32 u = va_arg(ap, unsigned int);
            fmt_int(&f, u, 0, 16, conv == 'X', (alt && u) ? (conv == 'X' ? "0X" : "0x") : "",
                    left, zero, width, prec);
            break;
        }
        case 'p': {   /* eight upper-case hex digits, as wsprintfA prints a pointer */
            FxU32 u = (FxU32)(size_t)va_arg(ap, void *);
            fmt_int(&f, u, 0, 16, 1, "", left, 1, width > 8 ? width : 8, -1);
            break;
        }
        case 'c': {
            char ch = (char)va_arg(ap, int);
            if (!left)
                fmt_pad(&f, ' ', width - 1);
            fmt_put(&f, ch);
            if (left)
                fmt_pad(&f, ' ', width - 1);
            break;
        }
        case 's': {
            const char *s = va_arg(ap, const char *);
            int len, i;
            if (!s)
                s = "(null)";
            for (len = 0; s[len] && (prec < 0 || len < prec); len++)
                ;
            if (!left)
                fmt_pad(&f, ' ', width - len);
            for (i = 0; i < len; i++)
                fmt_put(&f, s[i]);
            if (left)
                fmt_pad(&f, ' ', width - len);
            break;
        }
        case '%':
            fmt_put(&f, '%');
            break;
        default:      /* not a conversion mglx knows: written as it stands */
            fmt_put(&f, '%');
            fmt_put(&f, conv);
            break;
        }
    }
    f.dst[f.n] = 0;
    return f.n;
}

int mgl_fmt(char *dst, int cap, const char *fmt, ...)
{
    va_list ap;
    int n;
    va_start(ap, fmt);
    n = mgl_vfmt(dst, cap, fmt, ap);
    va_end(ap);
    return n;
}

/* value with `decimals` digits after the point (0..9), rounded half away from zero; "nan",
 * "inf" and "-inf" as such; magnitudes from 2^32 up as <mantissa>e+<exponent> */
int mgl_ftoa(char *dst, int cap, double value, int decimals)
{
    static const FxU32 pow10[10] = {
        1u, 10u, 100u, 1000u, 10000u, 100000u, 1000000u, 10000000u, 100000000u, 1000000000u
    };
    char tmp[64];
    int n = 0, e = 0, i;
    FxU32 ip, fp;
    double frac;
    if (decimals < 0)
        decimals = 0;
    if (decimals > 9)
        decimals = 9;
    if (value != value)
        return mgl_strcpyn(dst, cap, "nan");
    if (value < 0) {
        tmp[n++] = '-';
        value = -value;
    }
    if (value > 1.7976931348623157e308) {
        tmp[n] = 0;
        n += mgl_strcpyn(tmp + n, (int)sizeof tmp - n, "inf");
        return mgl_strcpyn(dst, cap, tmp);
    }
    while (value >= 4294967295.0) {
        value /= 10.0;
        e++;
    }
    ip = (FxU32)value;
    frac = value - (double)ip;
    fp = (FxU32)(frac * (double)pow10[decimals] + 0.5);
    if (fp >= pow10[decimals]) {   /* the fraction rounded up into the integer part; ip is
                                      at most 4294967294 here, so it cannot overflow */
        fp -= pow10[decimals];
        ip++;
    }
    n += mgl_fmt(tmp + n, (int)sizeof tmp - n, "%u", ip);
    if (decimals) {
        tmp[n++] = '.';
        for (i = decimals - 1; i >= 0; i--)
            tmp[n++] = (char)('0' + (fp / pow10[i]) % 10u);
    }
    if (e)
        n += mgl_fmt(tmp + n, (int)sizeof tmp - n, "e+%d", e);
    tmp[n] = 0;
    return mgl_strcpyn(dst, cap, tmp);
}

/* ======================================================================================
 * The switches
 * ====================================================================================== */
static const char *switch_bad[16];
static int switch_nbad;

static void switch_note_bad(const char *name)
{
    if (switch_nbad < (int)(sizeof switch_bad / sizeof switch_bad[0]))
        switch_bad[switch_nbad++] = name;
}

/* the value of an environment variable into buf: its length; 0 when unset or empty;
 * -1 when it does not fit (buf then empty) */
static int env_str(const char *name, char *buf, int cap)
{
#ifdef _WIN32
    DWORD n = GetEnvironmentVariableA(name, buf, (DWORD)cap);
    if (n >= (DWORD)cap) {
        buf[0] = 0;
        return -1;
    }
    if (n == 0)
        buf[0] = 0;
    return (int)n;
#else
    const char *v = mgl_host_getenv ? mgl_host_getenv(name) : 0;
    int len = mgl_strlen(v);
    if (len >= cap) {
        buf[0] = 0;
        return -1;
    }
    return mgl_strcpyn(buf, cap, v);
#endif
}

/* decimal, or hex after 0x; an unset switch is `def`; anything else is noted and `def` */
static int env_int(const char *name, int def)
{
    char buf[32];
    int n = env_str(name, buf, (int)sizeof buf), i = 0, neg = 0, any = 0;
    FxU32 v = 0;
    if (n == 0)
        return def;
    if (n < 0) {
        switch_note_bad(name);
        return def;
    }
    if (buf[0] == '-') {
        neg = 1;
        i = 1;
    }
    if (buf[i] == '0' && (buf[i + 1] == 'x' || buf[i + 1] == 'X')) {
        for (i += 2; buf[i]; i++, any = 1) {
            char c = buf[i];
            int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10
                  : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0 || v > 0x0fffffffu)
                break;
            v = v * 16u + (FxU32)d;
        }
    } else {
        for (; buf[i] >= '0' && buf[i] <= '9'; i++, any = 1) {
            if (v > 214748363u)
                break;
            v = v * 10u + (FxU32)(buf[i] - '0');
        }
    }
    if (!any || buf[i]) {
        switch_note_bad(name);
        return def;
    }
    return neg ? -(int)v : (int)v;
}

static const char *base_name(const char *path)
{
    const char *b = path;
    for (; *path; path++)
        if (*path == '\\' || *path == '/' || *path == ':')
            b = path + 1;
    return b;
}

void mgl_proc_init(void)
{
    char buf[260];
    int n, pers;
    if (mgl_proc.ready)
        return;
    mgl_proc.ready = 1;

#ifdef _WIN32
    n = (int)GetModuleFileNameA(NULL, buf, (DWORD)sizeof buf);
    if (n <= 0 || n >= (int)sizeof buf)
        buf[0] = 0;
    mgl_strcpyn(mgl_proc.exe, (int)sizeof mgl_proc.exe, base_name(buf));
    n = (int)GetModuleFileNameA((HMODULE)mgl_hinst, mgl_proc.dll, (DWORD)sizeof mgl_proc.dll);
    if (n <= 0 || n >= (int)sizeof mgl_proc.dll)
        mgl_proc.dll[0] = 0;
#else
    mgl_strcpyn(mgl_proc.exe, (int)sizeof mgl_proc.exe, "host");
    mgl_proc.dll[0] = 0;
#endif

    /* the switches a stub or a log line may need before any context exists */
    n = env_int("MGLX_LOG_MAX", 262144);
    if (n < 4096) {                 /* the header and a summary must fit */
        switch_note_bad("MGLX_LOG_MAX");
        n = 4096;
    }
    if (n > 64 * 1024 * 1024)
        n = 64 * 1024 * 1024;
    mgl_sw.log_max = (FxU32)n;
    mgl_sw.strict = env_int("MGLX_STRICT", 0) != 0;

    pers = env_int("MGLX_PERSONALITY", 0);
    mgl_proc.personality = mgl_personality_pick(mgl_proc.exe, pers);
    mgl_proc.personality_env = pers != 0 && mgl_proc.personality == pers;
    if (pers != 0 && !mgl_proc.personality_env)
        switch_note_bad("MGLX_PERSONALITY");

    n = env_str("MGLX_LOG", buf, (int)sizeof buf);
    if (n < 0) {
        switch_note_bad("MGLX_LOG");
        n = 0;
    }
    if (n > 0 && mgl_stricmp(buf, "off") == 0) {
        mgl_sw.log[0] = 0;
    } else if (n > 0) {
        mgl_strcpyn(mgl_sw.log, (int)sizeof mgl_sw.log, buf);
    } else {
        /* mglx.log beside the DLL */
        int dir = (int)(base_name(mgl_proc.dll) - mgl_proc.dll);
        if (dir + 9 >= (int)sizeof mgl_sw.log)
            dir = 0;
        mgl_strcpyn(mgl_sw.log, dir + 1, mgl_proc.dll);
        mgl_strcpyn(mgl_sw.log + dir, (int)sizeof mgl_sw.log - dir, "mglx.log");
    }
}

static void switches_report_bad(void)
{
    int i, n = switch_nbad;
    switch_nbad = 0;
    for (i = 0; i < n; i++)
        mgl_unsupported(switch_bad[i], 0);   /* the switch's value: see the switches line */
}

void mgl_switches_read(void)
{
    static const char *const dname[8] = {
        "MGLX_D1", "MGLX_D2", "MGLX_D3", "MGLX_D4", "MGLX_D5", "MGLX_D6", "MGLX_D7", "MGLX_D8"
    };
    char cull[8];
    int i, n;
    if (!mgl_proc.ready)
        mgl_proc_init();
    mgl_sw.strict = env_int("MGLX_STRICT", 0) != 0;
    n = env_int("MGLX_TRANSPORT", 1);
    /* 0 off, 2 the probe; any other value is on, as before the probe existed */
    mgl_sw.transport = n == 0 ? 0 : n == MGL_TRANSPORT_PROBE ? MGL_TRANSPORT_PROBE : 1;
    mgl_sw.validate = env_int("MGLX_VALIDATE", 0) != 0;
    mgl_sw.hdrfirst = env_int("MGLX_HDRFIRST", 0) != 0;
    mgl_sw.ident = env_int("MGLX_IDENT", 0) != 0;
    mgl_sw.personality = mgl_proc.personality_env ? mgl_proc.personality : 0;
    mgl_sw.ignore_activate = env_int("MGLX_IGNORE_ACTIVATE", 0) != 0;
    n = env_str("MGLX_CULL", cull, (int)sizeof cull);
    if (n == 0)
        mgl_sw.cull = MGL_CULL_DEFAULT;
    else if (n > 0 && mgl_stricmp(cull, "sw") == 0)
        mgl_sw.cull = MGL_CULL_SW;
    else if (n > 0 && mgl_stricmp(cull, "hw") == 0)
        mgl_sw.cull = MGL_CULL_HW;
    else {
        mgl_sw.cull = MGL_CULL_DEFAULT;
        switch_note_bad("MGLX_CULL");
    }
    n = env_int("MGLX_GUARD", 0);
    if (n < 0 || n > 4096) {
        switch_note_bad("MGLX_GUARD");
        n = 0;
    }
    mgl_sw.guard = n;
    mgl_sw.farclip = env_int("MGLX_FARCLIP", 1) != 0;
    mgl_sw.opt = 0;
    for (i = 0; i < 8; i++)
        if (env_int(dname[i], 0))
            mgl_sw.opt |= MGL_OPT(i + 1);
    mgl_log("switches: log=%s log_max=%u strict=%d transport=%d validate=%d ident=%d "
            "personality=%d%s ignore_activate=%d cull=%s guard=%d farclip=%d d=0x%02x%s",
            mgl_sw.log[0] ? mgl_sw.log : "off", mgl_sw.log_max, mgl_sw.strict,
            mgl_sw.transport, mgl_sw.validate, mgl_sw.ident, mgl_proc.personality,
            mgl_proc.personality_env ? "(MGLX_PERSONALITY)" : "(exe)",
            mgl_sw.ignore_activate,
            mgl_sw.cull == MGL_CULL_SW ? "sw" : mgl_sw.cull == MGL_CULL_HW ? "hw" : "default",
            mgl_sw.guard, mgl_sw.farclip, mgl_sw.opt,
            /* only when set: the line every timed run logs stays as it was (voodoo2/gate.py) */
            mgl_sw.hdrfirst ? " hdrfirst=1 (an emulator's store order: NOT for silicon)" : "");
    switches_report_bad();
}

/* ======================================================================================
 * The log file
 * ====================================================================================== */
enum { LOG_UNOPENED, LOG_OPEN, LOG_OFF, LOG_CLOSED };

#define LOG_LINE 1024
#define LOG_TAIL 192u       /* kept at the end of the file for the "!!! log full" line */

static int   log_state;
static FxU32 log_size;      /* bytes in the file, line endings included */
static FxU32 log_soft;      /* ordinary lines stop here */
static FxU32 log_hard;      /* nothing goes past here */
static int   log_cut;       /* the truncation line was written */
static int   log_full;      /* the "log full" line was written */
static int   log_batch;     /* in the summary: "!!!" lines are flushed once, at its end */
static FxU32 log_dropped;   /* lines the cap dropped */
static char  log_line[LOG_LINE];
static char  log_tmp[LOG_LINE];
#ifdef _WIN32
static char  log_out[LOG_LINE + 2];
static HANDLE log_h = INVALID_HANDLE_VALUE;
#endif

/* one line and its line ending, in one write */
static void log_raw(const char *s, int len)
{
#ifdef _WIN32
    DWORD w = 0;
    int i;
    if (len > LOG_LINE)
        len = LOG_LINE;
    for (i = 0; i < len; i++)
        log_out[i] = s[i];
    log_out[len] = '\r';
    log_out[len + 1] = '\n';
    WriteFile(log_h, log_out, (DWORD)len + 2u, &w, NULL);
#else
    if (mgl_host_sink)
        mgl_host_sink(s, len);
#endif
    log_size += (FxU32)len + 2u;
}

void mgl_log_flush(void)
{
#ifdef _WIN32
    if (log_state == LOG_OPEN)
        FlushFileBuffers(log_h);
#endif
}

static void log_emit(const char *s, int len, int important);

static void log_open(void)
{
    FxU32 reserve, restarted = 0;
    int n;
    if (log_state != LOG_UNOPENED)
        return;
    if (!mgl_proc.ready)
        mgl_proc_init();
    if (!mgl_sw.log[0]) {
        log_state = LOG_OFF;
        return;
    }
    log_hard = mgl_sw.log_max;
    reserve = log_hard >= 16384u ? 8192u : log_hard / 2u;
    log_soft = log_hard - reserve;
#ifdef _WIN32
    {
        HANDLE h = CreateFileA(mgl_sw.log, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        DWORD pos;
        if (h == INVALID_HANDLE_VALUE) {
            log_state = LOG_OFF;
            return;
        }
        pos = SetFilePointer(h, 0, NULL, FILE_END);
        if (pos == 0xffffffffu || pos + 2048u > log_soft) {
            /* full, or nearly: start it again (a failed seek also lands here) */
            CloseHandle(h);
            h = CreateFileA(mgl_sw.log, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
            if (h == INVALID_HANDLE_VALUE) {
                log_state = LOG_OFF;
                return;
            }
            restarted = pos == 0xffffffffu ? 1u : pos;
            pos = 0;
        }
        log_h = h;
        log_size = pos;
    }
#else
    log_size = 0;
#endif
    log_state = LOG_OPEN;

    /* the first line (plan section 5.3) */
    n = mgl_fmt(log_tmp, LOG_LINE, "%s %s %s personality=%d exe=%s", mgl_version, MGLX_GIT,
                MGLX_DATE, mgl_proc.personality, mgl_proc.exe);
    log_emit(log_tmp, n, 1);
    n = mgl_fmt(log_tmp, LOG_LINE, "dll %s, log %s, log_max %u", mgl_proc.dll[0] ?
                mgl_proc.dll : "(unknown)", mgl_sw.log, mgl_sw.log_max);
    log_emit(log_tmp, n, 0);
    if (restarted) {
        n = mgl_fmt(log_tmp, LOG_LINE, "the log was full (%u bytes): started again", restarted);
        log_emit(log_tmp, n, 0);
    }
    if (mgl_build_mode[0]) {
        n = mgl_strcpyn(log_tmp, LOG_LINE, mgl_build_mode);
        log_emit(log_tmp, n, mgl_build_mode[0] == '!');
    }
    mgl_log_flush();
    switches_report_bad();
}

static void log_emit(const char *s, int len, int important)
{
    FxU32 need = (FxU32)len + 2u, limit;
    if (log_state == LOG_UNOPENED)
        log_open();
    if (log_state != LOG_OPEN)
        return;
    limit = log_hard - LOG_TAIL;   /* log_hard is at least 4096 once the log is open */
    if (!important && log_size + need > log_soft) {
        log_dropped++;
        if (!log_cut) {
            char cut[160];
            int n = mgl_fmt(cut, (int)sizeof cut, "!!! log truncated at %u bytes (MGLX_LOG_MAX "
                            "%u): later ordinary lines dropped", log_size, mgl_sw.log_max);
            log_cut = 1;
            if (log_size + (FxU32)n + 2u <= limit) {
                log_raw(cut, n);
                mgl_log_flush();
            }
        }
        return;
    }
    if (log_size + need > limit) {
        log_dropped++;
        if (!log_full) {
            char full[160];   /* n + 2 <= LOG_TAIL */
            int n = mgl_fmt(full, (int)sizeof full, "!!! log full at %u bytes (MGLX_LOG_MAX "
                            "%u): later lines dropped", log_size, mgl_sw.log_max);
            log_full = 1;
            if (log_size + (FxU32)n + 2u <= log_hard) {
                log_raw(full, n);
                mgl_log_flush();
            }
        }
        return;
    }
    log_raw(s, len);
    if (important && !log_batch)
        mgl_log_flush();
}

static void log_emitf(int important, const char *fmt, ...) MGL_PRINTF(2, 3);
static void log_emitf(int important, const char *fmt, ...)
{
    va_list ap;
    int n;
    if (log_state == LOG_UNOPENED)
        log_open();
    if (log_state != LOG_OPEN)
        return;
    va_start(ap, fmt);
    n = mgl_vfmt(log_line, LOG_LINE, fmt, ap);
    va_end(ap);
    log_emit(log_line, n, important);
}

void mgl_log(const char *fmt, ...)
{
    va_list ap;
    int n;
    if (!mgl_proc.ready)
        mgl_proc_init();
    if (log_state == LOG_UNOPENED)
        log_open();   /* before formatting: the header is written first */
    if (log_state != LOG_OPEN)
        return;
    va_start(ap, fmt);
    n = mgl_vfmt(log_line, LOG_LINE, fmt, ap);
    va_end(ap);
    if (n == LOG_LINE - 1) {
        log_line[n - 3] = log_line[n - 2] = log_line[n - 1] = '.';
    }
    log_emit(log_line, n, n >= 3 && log_line[0] == '!' && log_line[1] == '!' && log_line[2] == '!');
}

void mgl_log_close(void)
{
    if (log_state == LOG_OPEN) {
        mgl_log_flush();
#ifdef _WIN32
        CloseHandle(log_h);
        log_h = INVALID_HANDLE_VALUE;
#endif
    }
    log_state = LOG_CLOSED;
}

/* ======================================================================================
 * STUB and UNSUPPORTED: logged once, counted always
 * ====================================================================================== */
enum { ONCE_STUB, ONCE_UNSUPPORTED, ONCE_NOCONTEXT };

typedef struct {
    const char *s;      /* the name: a string that lives as long as the DLL */
    FxU32 v;
    FxU32 kind;
    FxU32 count;
} Once;

#define ONCE_N 1024     /* a power of two; 310 stubs fit with room to spare */

static Once  once_t[ONCE_N];
static Once *once_order[ONCE_N];
static int   once_n;
static FxU32 once_lost;   /* events the full table could not hold */
static int   in_strict;

/* the entry for (kind, s, v); *fresh = 1 when it was just made. NULL when the table is full. */
static Once *once_find(FxU32 kind, const char *s, FxU32 v, int *fresh)
{
    FxU32 h = 2166136261u ^ kind;
    const unsigned char *p = (const unsigned char *)s;
    int i;
    for (; *p; p++)
        h = (h ^ *p) * 16777619u;
    h = (h ^ v) * 16777619u;
    *fresh = 0;
    for (i = 0; i < ONCE_N; i++) {
        Once *e = &once_t[(h + (FxU32)i) & (ONCE_N - 1)];
        if (!e->s) {
            if (once_n >= ONCE_N - 1)
                return 0;
            e->s = s;
            e->v = v;
            e->kind = kind;
            once_order[once_n++] = e;
            *fresh = 1;
            return e;
        }
        if (e->kind == kind && e->v == v && (e->s == s || mgl_strcmp(e->s, s) == 0))
            return e;
    }
    return 0;
}

static void strict_exit(void)
{
    if (in_strict)
        return;
    in_strict = 1;
    log_emitf(1, "!!! MGLX_STRICT=1: ending the process with exit code 3");
#ifdef _WIN32
    if (mgl_live && !mgl_live->fb.lfb_locked)
        mgl_ctx_destroy(mgl_live, "MGLX_STRICT");   /* puts the display back */
#endif
    mgl_summary("MGLX_STRICT");
    mgl_log_close();
#ifdef _WIN32
    ExitProcess(3);
#else
    if (mgl_host_exit)
        mgl_host_exit(3);
    in_strict = 0;   /* a host test's exit hook may return */
#endif
}

/* one STUB/UNSUPPORTED event: count it, log the first of its kind, honour MGLX_STRICT */
static void once_event(FxU32 kind, const char *s, FxU32 v)
{
    int fresh;
    Once *e;
    if (!mgl_proc.ready)
        mgl_proc_init();
    if (!s)
        s = "(null)";
    if (kind == ONCE_STUB)
        mgl_stats.stubs++;
    else
        mgl_stats.unsupported++;
    e = once_find(kind, s, v, &fresh);
    if (e)
        e->count++;
    else
        once_lost++;
    if (fresh || (!e && once_lost == 1)) {
        if (kind == ONCE_STUB)
            log_emitf(1, "!!! STUB %s", s);
        else if (kind == ONCE_UNSUPPORTED)
            log_emitf(1, "!!! UNSUPPORTED %s 0x%04x", s, v);
        else
            log_emitf(1, "!!! UNSUPPORTED %s without a current context", s);
        if (!e)
            log_emitf(1, "!!! the STUB/UNSUPPORTED table is full: later new events are "
                      "counted, not named");
    }
    if (mgl_sw.strict)
        strict_exit();
}

void mgl_stub(const char *name)
{
    once_event(ONCE_STUB, name, 0);
}

void mgl_unsupported(const char *what, FxU32 value)
{
    once_event(ONCE_UNSUPPORTED, what, value);
}

void mgl_nocontext(const char *name)
{
    once_event(ONCE_NOCONTEXT, name, 0);
}

/* ======================================================================================
 * The summary (wglDeleteContext, DLL detach, MGLX_STRICT)
 * ====================================================================================== */
void mgl_summary(const char *why)
{
    static const char *const names[] = {
#define MGL_STAT_NAME(name) #name,
        MGL_STATS(MGL_STAT_NAME)
#undef MGL_STAT_NAME
    };
    const FxU32 *v = (const FxU32 *)(const void *)&mgl_stats;
    int i, n, any = 0, count = (int)(sizeof names / sizeof names[0]);
    char line[200];

    if (log_state == LOG_CLOSED || log_state == LOG_OFF)
        return;
    for (i = 0; i < count; i++)
        any |= v[i] != 0;
    if (log_state == LOG_UNOPENED && !any && once_n == 0 && once_lost == 0)
        return;   /* nothing happened: no file */
    if (!why)
        why = "";

    log_batch = 1;   /* one flush for the whole summary, at its end */
    n = mgl_fmt(line, (int)sizeof line, "summary %s:", why);
    for (i = 0; i < count; i++) {
        char item[48];
        int k;
        if (!v[i])
            continue;
        k = mgl_fmt(item, (int)sizeof item, " %s=%u", names[i], v[i]);
        if (n + k >= (int)sizeof line - 1) {
            log_emitf(1, "%s", line);
            n = mgl_fmt(line, (int)sizeof line, "summary %s (more):", why);
        }
        n += mgl_strcpyn(line + n, (int)sizeof line - n, item);
    }
    if (!any)
        n += mgl_strcpyn(line + n, (int)sizeof line - n, " nothing counted");
    log_emitf(1, "%s", line);

    for (i = 0; i < once_n; i++) {
        const Once *e = once_order[i];
        if (e->kind == ONCE_STUB)
            log_emitf(1, "!!! STUB %s: %u call(s)", e->s, e->count);
        else if (e->kind == ONCE_UNSUPPORTED)
            log_emitf(1, "!!! UNSUPPORTED %s 0x%04x: %u time(s)", e->s, e->v, e->count);
        else
            log_emitf(1, "!!! UNSUPPORTED %s without a current context: %u call(s)", e->s,
                      e->count);
    }
    if (once_lost)
        log_emitf(1, "!!! %u STUB/UNSUPPORTED event(s) were not in the table", once_lost);
    if (log_dropped)
        log_emitf(1, "summary %s: %u log line(s) dropped by MGLX_LOG_MAX", why, log_dropped);
    log_batch = 0;
    mgl_log_flush();
}
