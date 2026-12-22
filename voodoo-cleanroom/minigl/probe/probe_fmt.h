/* SPDX-License-Identifier: MIT */
/*
 * probe_fmt.h - mglprobe's results-file records, typed value tokens and MD5. Pure: no
 * windows.h and no C library, so the same code builds into mglprobe.exe (mingw, no CRT) and
 * into the host test (tests/python/test_minigl_probe.py), which parses what it writes.
 *
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence.
 *
 * The grammar (results format 1; README.md "Results format" is the reference):
 *   line    = tag *( SP item ) CRLF
 *   tag     = [A-Za-z][A-Za-z0-9_-]*
 *   item    = key "=" value / value
 *   key     = [a-z_][a-z0-9_]*
 *   value   = scalar *( "," scalar )          (no scalar at all: an empty list)
 *   scalar  = quoted / typed / int / word
 *   quoted  = DQUOTE *( printable but DQUOTE and "\" / "\\" / "\"" / "\x" 2hex ) DQUOTE
 *   typed   = "x:" 8hex     unsigned 32-bit
 *           / "e:" 4*8hex   GL enum, at least four digits, no extra leading zeros
 *           / "f:" 8hex     IEEE single, its bits
 *           / "d:" 16hex    IEEE double, its bits
 *           / "p:" 8hex     address
 *           / "h:" *2hex    bytes
 *           / "m:" 32hex    MD5 of bytes
 *   int     = "-"? digits   (decimal, no leading zeros)
 *   word    = [A-Za-z_][A-Za-z0-9_.+-]*
 * Hex digits are lower case. Floats are never written in decimal: formatting a decimal at the
 * x87 precision Quake II runs at (24 bits) would itself round, and the host prints decimals.
 */
#ifndef MGLPROBE_FMT_H
#define MGLPROBE_FMT_H

typedef struct pf_buf {
    char *p;
    unsigned len;
    unsigned cap;
    int overflow;
} pf_buf;

static void pf_init(pf_buf *b, char *mem, unsigned cap)
{
    b->p = mem;
    b->len = 0;
    b->cap = cap;
    b->overflow = 0;
    if (cap)
        mem[0] = 0;
}

/* one byte; the last byte of the buffer stays free for the terminating NUL */
static void pf_ch(pf_buf *b, char c)
{
    if (b->len + 1 < b->cap) {
        b->p[b->len++] = c;
        b->p[b->len] = 0;
    } else {
        b->overflow = 1;
    }
}

static void pf_s(pf_buf *b, const char *s)
{
    while (*s)
        pf_ch(b, *s++);
}

static const char pf_hexd[] = "0123456789abcdef";

static void pf_hexn(pf_buf *b, unsigned v, int digits)
{
    int i;
    for (i = digits - 1; i >= 0; i--)
        pf_ch(b, pf_hexd[(v >> (4 * i)) & 15u]);
}

static void pf_u(pf_buf *b, unsigned v)
{
    char t[12];
    int n = 0;
    do {
        t[n++] = (char)('0' + v % 10u);
        v /= 10u;
    } while (v);
    while (n)
        pf_ch(b, t[--n]);
}

static void pf_i(pf_buf *b, int v)
{
    if (v < 0) {
        pf_ch(b, '-');
        pf_u(b, 0u - (unsigned)v);
    } else {
        pf_u(b, (unsigned)v);
    }
}

static void pf_x(pf_buf *b, unsigned v)
{
    pf_s(b, "x:");
    pf_hexn(b, v, 8);
}

static void pf_e(pf_buf *b, unsigned v)
{
    int n = 4;
    while (n < 8 && (v >> (4 * n)))
        n++;
    pf_s(b, "e:");
    pf_hexn(b, v, n);
}

static void pf_p(pf_buf *b, const void *p)
{
    pf_s(b, "p:");
    pf_hexn(b, (unsigned)(unsigned long)p, 8);
}

/* a float or a double from its bits in memory, so no x87 load can touch a NaN's payload */
static void pf_fbits(pf_buf *b, unsigned bits)
{
    pf_s(b, "f:");
    pf_hexn(b, bits, 8);
}

static void pf_dbits(pf_buf *b, unsigned lo, unsigned hi)
{
    pf_s(b, "d:");
    pf_hexn(b, hi, 8);
    pf_hexn(b, lo, 8);
}

typedef union pf_fu { float f; unsigned u; } pf_fu;
typedef union pf_du { double d; unsigned u[2]; } pf_du;

static void pf_f(pf_buf *b, float f)
{
    pf_fu x;
    x.f = f;
    pf_fbits(b, x.u);
}

static void pf_d(pf_buf *b, double d)
{
    pf_du x;
    x.d = d;
    pf_dbits(b, x.u[0], x.u[1]);
}

static int pf_isword(const char *s)
{
    unsigned n = 0;
    char c = s[0];
    if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_'))
        return 0;
    for (; s[n]; n++) {
        c = s[n];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == '_' || c == '.' || c == '+' || c == '-'))
            return 0;
        if (n > 200)
            return 0;
    }
    return 1;
}

/* a quoted string of at most n bytes, ending early at a NUL */
static void pf_quote(pf_buf *b, const char *s, unsigned n)
{
    unsigned i;
    pf_ch(b, '"');
    for (i = 0; i < n && s[i]; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '\\') {
            pf_s(b, "\\\\");
        } else if (c == '"') {
            pf_s(b, "\\\"");
        } else if (c < 0x20 || c > 0x7e) {
            pf_s(b, "\\x");
            pf_hexn(b, c, 2);
        } else {
            pf_ch(b, (char)c);
        }
    }
    pf_ch(b, '"');
}

/* a word when it is one, otherwise the same text quoted (the host encoder does the same) */
static void pf_word(pf_buf *b, const char *s)
{
    if (pf_isword(s))
        pf_s(b, s);
    else
        pf_quote(b, s, 8192);
}

static void pf_hexbytes(pf_buf *b, const unsigned char *p, unsigned n)
{
    unsigned i;
    pf_s(b, "h:");
    for (i = 0; i < n; i++)
        pf_hexn(b, p[i], 2);
}

/* ---- MD5 (RFC 1321's algorithm, written from its description) ---- */

typedef struct pf_md5 {
    unsigned h[4];
    unsigned char blk[64];
    unsigned fill;
    unsigned nlo, nhi;  /* message length in bytes */
} pf_md5;

static const unsigned pf_md5_k[64] = {
    0xd76aa478u, 0xe8c7b756u, 0x242070dbu, 0xc1bdceeeu,
    0xf57c0fafu, 0x4787c62au, 0xa8304613u, 0xfd469501u,
    0x698098d8u, 0x8b44f7afu, 0xffff5bb1u, 0x895cd7beu,
    0x6b901122u, 0xfd987193u, 0xa679438eu, 0x49b40821u,
    0xf61e2562u, 0xc040b340u, 0x265e5a51u, 0xe9b6c7aau,
    0xd62f105du, 0x02441453u, 0xd8a1e681u, 0xe7d3fbc8u,
    0x21e1cde6u, 0xc33707d6u, 0xf4d50d87u, 0x455a14edu,
    0xa9e3e905u, 0xfcefa3f8u, 0x676f02d9u, 0x8d2a4c8au,
    0xfffa3942u, 0x8771f681u, 0x6d9d6122u, 0xfde5380cu,
    0xa4beea44u, 0x4bdecfa9u, 0xf6bb4b60u, 0xbebfbc70u,
    0x289b7ec6u, 0xeaa127fau, 0xd4ef3085u, 0x04881d05u,
    0xd9d4d039u, 0xe6db99e5u, 0x1fa27cf8u, 0xc4ac5665u,
    0xf4292244u, 0x432aff97u, 0xab9423a7u, 0xfc93a039u,
    0x655b59c3u, 0x8f0ccc92u, 0xffeff47du, 0x85845dd1u,
    0x6fa87e4fu, 0xfe2ce6e0u, 0xa3014314u, 0x4e0811a1u,
    0xf7537e82u, 0xbd3af235u, 0x2ad7d2bbu, 0xeb86d391u,
};

static const unsigned char pf_md5_r[64] = {
    7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22,
    5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20,
    4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23,
    6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21,
};

static void pf_md5_block(unsigned h[4], const unsigned char *p)
{
    unsigned w[16], a = h[0], b = h[1], c = h[2], d = h[3], f, t;
    unsigned i, g;
    for (i = 0; i < 16; i++)
        w[i] = (unsigned)p[4 * i] | ((unsigned)p[4 * i + 1] << 8) |
               ((unsigned)p[4 * i + 2] << 16) | ((unsigned)p[4 * i + 3] << 24);
    for (i = 0; i < 64; i++) {
        if (i < 16) {
            f = (b & c) | (~b & d);
            g = i;
        } else if (i < 32) {
            f = (d & b) | (~d & c);
            g = (5 * i + 1) & 15;
        } else if (i < 48) {
            f = b ^ c ^ d;
            g = (3 * i + 5) & 15;
        } else {
            f = c ^ (b | ~d);
            g = (7 * i) & 15;
        }
        t = d;
        d = c;
        c = b;
        f = a + f + pf_md5_k[i] + w[g];
        b = b + ((f << pf_md5_r[i]) | (f >> (32 - pf_md5_r[i])));
        a = t;
    }
    h[0] += a;
    h[1] += b;
    h[2] += c;
    h[3] += d;
}

static void pf_md5_init(pf_md5 *m)
{
    m->h[0] = 0x67452301u;
    m->h[1] = 0xefcdab89u;
    m->h[2] = 0x98badcfeu;
    m->h[3] = 0x10325476u;
    m->fill = 0;
    m->nlo = 0;
    m->nhi = 0;
}

static void pf_md5_update(pf_md5 *m, const void *data, unsigned n)
{
    const unsigned char *p = (const unsigned char *)data;
    unsigned old = m->nlo;
    m->nlo += n;
    if (m->nlo < old)
        m->nhi++;
    while (n) {
        unsigned take = 64 - m->fill;
        unsigned i;
        if (take > n)
            take = n;
        for (i = 0; i < take; i++)
            m->blk[m->fill + i] = p[i];
        m->fill += take;
        p += take;
        n -= take;
        if (m->fill == 64) {
            pf_md5_block(m->h, m->blk);
            m->fill = 0;
        }
    }
}

static void pf_md5_final(pf_md5 *m, unsigned char out[16])
{
    unsigned char pad[72];
    unsigned i, padn, lo = m->nlo << 3, hi = (m->nhi << 3) | (m->nlo >> 29);
    padn = (m->fill < 56) ? 56 - m->fill : 120 - m->fill;
    pad[0] = 0x80;
    for (i = 1; i < padn; i++)
        pad[i] = 0;
    for (i = 0; i < 4; i++) {
        pad[padn + i] = (unsigned char)(lo >> (8 * i));
        pad[padn + 4 + i] = (unsigned char)(hi >> (8 * i));
    }
    pf_md5_update(m, pad, padn + 8);
    for (i = 0; i < 16; i++)
        out[i] = (unsigned char)(m->h[i >> 2] >> (8 * (i & 3)));
}

static void pf_md5_hexof(const unsigned char d[16], char out[33])
{
    unsigned i;
    for (i = 0; i < 16; i++) {
        out[2 * i] = pf_hexd[d[i] >> 4];
        out[2 * i + 1] = pf_hexd[d[i] & 15];
    }
    out[32] = 0;
}

static void pf_md5_hex(const void *data, unsigned n, char out[33])
{
    pf_md5 m;
    unsigned char d[16];
    pf_md5_init(&m);
    pf_md5_update(&m, data, n);
    pf_md5_final(&m, d);
    pf_md5_hexof(d, out);
}

/* ---- records ---- */

/*
 * pf_vrec appends fmt to b, replacing each conversion with one value token or a comma list:
 *   %i int            %u unsigned          %x unsigned as x:            %e GL enum as e:
 *   %f float (passed as double, as C passes it)                         %d double
 *   %p pointer        %s word (quoted if it is not one)                 %q C string, quoted
 *   %Q char *, unsigned n: at most n bytes, quoted
 *   %r four ints: x,y,w,h
 *   %L C string holding a comma list of words: written as it stands when every item is a word,
 *      quoted otherwise
 *   %m unsigned char[16], an MD5 digest, as m:
 *   %I int *, n       %U unsigned *, n     %X unsigned *, n as x:       %E unsigned *, n as e:
 *   %F float *, n     %D double *, n       (read as bits: no x87 load)
 *   %H bytes *, n as h:                    %M bytes *, n as their MD5, m:
 *   %% a percent sign
 * Everything else in fmt is copied as it stands: keys, "=" and the spaces between items.
 */
static void pf_vrec(pf_buf *b, const char *fmt, __builtin_va_list ap)
{
    const char *s = fmt;
    while (*s) {
        char c = *s++;
        if (c != '%') {
            pf_ch(b, c);
            continue;
        }
        c = *s++;
        switch (c) {
        case 'i':
            pf_i(b, __builtin_va_arg(ap, int));
            break;
        case 'u':
            pf_u(b, __builtin_va_arg(ap, unsigned));
            break;
        case 'x':
            pf_x(b, __builtin_va_arg(ap, unsigned));
            break;
        case 'e':
            pf_e(b, __builtin_va_arg(ap, unsigned));
            break;
        case 'f': {
            double v = __builtin_va_arg(ap, double);
            pf_f(b, (float)v);
            break;
        }
        case 'd':
            pf_d(b, __builtin_va_arg(ap, double));
            break;
        case 'p':
            pf_p(b, __builtin_va_arg(ap, const void *));
            break;
        case 's':
            pf_word(b, __builtin_va_arg(ap, const char *));
            break;
        case 'q':
            pf_quote(b, __builtin_va_arg(ap, const char *), 8192);
            break;
        case 'Q': {
            const char *q = __builtin_va_arg(ap, const char *);
            unsigned n = __builtin_va_arg(ap, unsigned);
            pf_quote(b, q, n);
            break;
        }
        case 'L': {
            const char *q = __builtin_va_arg(ap, const char *);
            char item[208];
            unsigned n = 0, ok = 1, k = 0;
            if (!q[0])
                break; /* an empty list: the key and "=" alone */
            for (;; k++) {
                if (q[k] == ',' || q[k] == 0) {
                    item[n] = 0;
                    if (!pf_isword(item))
                        ok = 0;
                    n = 0;
                    if (q[k] == 0)
                        break;
                } else if (n < 200) {
                    item[n++] = q[k];
                } else {
                    ok = 0;
                }
            }
            if (ok)
                pf_s(b, q);
            else
                pf_quote(b, q, 8192);
            break;
        }
        case 'm': {
            const unsigned char *v = __builtin_va_arg(ap, const unsigned char *);
            char h[33];
            pf_md5_hexof(v, h);
            pf_s(b, "m:");
            pf_s(b, h);
            break;
        }
        case 'r': {
            int k;
            for (k = 0; k < 4; k++) {
                if (k)
                    pf_ch(b, ',');
                pf_i(b, __builtin_va_arg(ap, int));
            }
            break;
        }
        case 'I':
        case 'U':
        case 'X':
        case 'E':
        case 'F': {
            const unsigned *v = __builtin_va_arg(ap, const unsigned *);
            unsigned n = __builtin_va_arg(ap, unsigned), k;
            for (k = 0; k < n; k++) {
                if (k)
                    pf_ch(b, ',');
                if (c == 'I')
                    pf_i(b, (int)v[k]);
                else if (c == 'U')
                    pf_u(b, v[k]);
                else if (c == 'X')
                    pf_x(b, v[k]);
                else if (c == 'E')
                    pf_e(b, v[k]);
                else
                    pf_fbits(b, v[k]);
            }
            break;
        }
        case 'D': {
            const unsigned *v = __builtin_va_arg(ap, const unsigned *);
            unsigned n = __builtin_va_arg(ap, unsigned), k;
            for (k = 0; k < n; k++) {
                if (k)
                    pf_ch(b, ',');
                pf_dbits(b, v[2 * k], v[2 * k + 1]);
            }
            break;
        }
        case 'H': {
            const unsigned char *v = __builtin_va_arg(ap, const unsigned char *);
            unsigned n = __builtin_va_arg(ap, unsigned);
            pf_hexbytes(b, v, n);
            break;
        }
        case 'M': {
            const unsigned char *v = __builtin_va_arg(ap, const unsigned char *);
            unsigned n = __builtin_va_arg(ap, unsigned);
            char h[33];
            pf_md5_hex(v, n, h);
            pf_s(b, "m:");
            pf_s(b, h);
            break;
        }
        case '%':
            pf_ch(b, '%');
            break;
        default:
            /* an unknown conversion is a bug in the caller: make it visible, not silent */
            pf_s(b, "BADFMT");
            break;
        }
    }
}

/* one whole line: tag, the items, CR LF */
static void pf_line(pf_buf *b, const char *tag, const char *fmt, __builtin_va_list ap)
{
    pf_s(b, tag);
    if (fmt && *fmt) {
        pf_ch(b, ' ');
        pf_vrec(b, fmt, ap);
    }
    pf_s(b, "\r\n");
}

#endif /* MGLPROBE_FMT_H */
