/* test_minigl_probefmt.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/probe/probe_fmt.h,
 * the writer of mglprobe's results format 1 and its MD5 (WP2 of
 * voodoo-cleanroom/docs/v2-minigl-plan.md, 2026-12-22).
 *
 * mglprobe runs on .243 (Windows 98, no C runtime) and, under DN1, against 3dfx's MiniGLs.
 * Every reading it takes reaches the host only through these records, so a writer bug turns
 * into a wrong table with nothing to say so. Asserted, each against the value the bug would give:
 *   - MD5 matches RFC 1321's test suite and hashlib at every padding boundary (55, 56, 63, 64,
 *     65, 119, 120, 128 bytes), whether fed in one piece or in odd chunks;
 *   - e: is 4 hex digits and more only when needed: 0x0de1 gives e:0de1 (fixed width would give
 *     e:00000de1) and 0x10000 gives e:10000 (a 16-bit field would give e:0000);
 *   - INT_MIN gives -2147483648 (negating it as an int overflows);
 *   - %f writes the float's bits: 1.0f gives f:3f800000, not a decimal, and -0.0 keeps its
 *     sign bit (f:80000000, not f:00000000). %d writes the double's high word first
 *     (d:3ff0000000000000, not d:000000003ff00000);
 *   - a word stays bare up to 201 characters and is quoted from 202. A %L list is bare only
 *     when every item is a word, and is otherwise quoted whole;
 *   - quoting escapes \ and " and writes every byte outside 0x20-0x7e as \xHH in lower case.
 *     %Q stops at n or at a NUL;
 *   - an unknown conversion writes BADFMT, which is visible, instead of nothing;
 *   - a line that does not fit sets overflow and never writes past its buffer.
 * tests/python/test_minigl_probe.py checks the same writer against the host reader probefmt.py.
 */
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/probe/probe_fmt.h"

static char g_mem[65536];

/* one record through pf_line, as mglprobe's rec() writes it */
static const char *line(const char *tag, const char *fmt, ...)
{
    pf_buf b;
    va_list ap;
    va_start(ap, fmt);
    pf_init(&b, g_mem, sizeof g_mem);
    pf_line(&b, tag, fmt, ap);
    va_end(ap);
    return b.overflow ? "OVERFLOW" : b.p;
}

static int is(const char *got, const char *want)
{
    if (strcmp(got, want) == 0)
        return 1;
    fprintf(stderr, "    got  [%s]\n    want [%s]\n", got, want);
    return 0;
}

/* the value a bug would give: different from got, said only when it is not */
static int isnt(const char *got, const char *bad)
{
    if (strcmp(got, bad) != 0)
        return 1;
    fprintf(stderr, "    got the buggy value [%s]\n", got);
    return 0;
}

static void md5_of(const void *p, unsigned n, char hex[33])
{
    pf_md5_hex(p, n, hex);
}

TEST(md5_matches_rfc1321_and_every_padding_boundary)
{
    static const struct { const char *s, *d; } v[] = {
        { "", "d41d8cd98f00b204e9800998ecf8427e" },
        { "a", "0cc175b9c0f1b6a831c399e269772661" },
        { "abc", "900150983cd24fb0d6963f7d28e17f72" },
        { "message digest", "f96b697d7cb7938d525a2f31aaf161d0" },
        { "abcdefghijklmnopqrstuvwxyz", "c3fcd3d76192e4007dfb496cca67e13b" },
        { "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
          "d174ab98d277d9f5a5611c2c9f419d9f" },
        { "1234567890123456789012345678901234567890123456789012345678901234567890"
          "1234567890", "57edf4a22be3c955ac49da2e2107b67a" },
    };
    /* 'a' repeated n times, digests from Python's hashlib */
    static const struct { unsigned n; const char *d; } w[] = {
        { 55, "ef1772b6dff9a122358552954ad0df65" }, { 56, "3b0c8ac703f828b04c6c197006d17218" },
        { 63, "b06521f39153d618550606be297466d5" }, { 64, "014842d480b571495a4a0363793f7367" },
        { 65, "c743a45e0d2e6a95cb859adae0248435" }, { 119, "8a7bd0732ed6a28ce75f6dabc90e1613" },
        { 120, "5f61c0ccad4cac44c75ff505e1f1e537" }, { 128, "e510683b3f5ffe4093d021808bc6ff70" },
        { 1000, "cabe45dcc9ae5b66ba86600cca6b8ba8" },
    };
    static unsigned char a[1000], all[256];
    char h[33];
    unsigned i, k;
    for (i = 0; i < sizeof v / sizeof v[0]; i++) {
        md5_of(v[i].s, (unsigned)strlen(v[i].s), h);
        CHECK(is(h, v[i].d), "RFC 1321 test suite");
    }
    memset(a, 'a', sizeof a);
    for (i = 0; i < sizeof w / sizeof w[0]; i++) {
        pf_md5 m;
        unsigned char d[16];
        md5_of(a, w[i].n, h);
        CHECK(is(h, w[i].d), "padding boundary, one piece");
        /* the same bytes in chunks of 1, 7, 13, ... bytes */
        pf_md5_init(&m);
        for (k = 0; k < w[i].n;) {
            unsigned c = 1 + (k % 23u);
            if (c > w[i].n - k)
                c = w[i].n - k;
            pf_md5_update(&m, a + k, c);
            k += c;
        }
        pf_md5_final(&m, d);
        pf_md5_hexof(d, h);
        CHECK(is(h, w[i].d), "padding boundary, in chunks");
    }
    for (i = 0; i < 256; i++)
        all[i] = (unsigned char)i;
    md5_of(all, 256, h);
    CHECK(is(h, "e2c865db4162bed963bfaa9ef6ac18f0"), "bytes 0-255");
    /* the bug a length mix-up gives: 55 and 56 bytes must not share a digest */
    md5_of(a, 55, h);
    CHECK(isnt(h, "3b0c8ac703f828b04c6c197006d17218"), "55 bytes is not 56 bytes");
}

TEST(enums_are_four_digits_and_more_only_when_needed)
{
    CHECK(is(line("t", "e=%e", 0x0de1u), "t e=e:0de1\r\n"), "e:0de1");
    CHECK(isnt(line("t", "e=%e", 0x0de1u), "t e=e:00000de1\r\n"), "not fixed width");
    CHECK(is(line("t", "e=%e", 0u), "t e=e:0000\r\n"), "zero");
    CHECK(is(line("t", "e=%e", 0x10000u), "t e=e:10000\r\n"), "17 bits");
    CHECK(isnt(line("t", "e=%e", 0x10000u), "t e=e:0000\r\n"), "not truncated to 16 bits");
    CHECK(is(line("t", "e=%e", 0xffffffffu), "t e=e:ffffffff\r\n"), "32 bits");
    CHECK(is(line("t", "e=%E", (const unsigned[]){ 0x8370u, 0x1234u }, 2u),
             "t e=e:8370,e:1234\r\n"), "a list");
}

TEST(integers_and_hex)
{
    CHECK(is(line("t", "a=%i b=%i c=%i", 0, -1, INT_MIN), "t a=0 b=-1 c=-2147483648\r\n"),
          "INT_MIN");
    CHECK(is(line("t", "a=%u b=%x", 4294967295u, 0x7fu), "t a=4294967295 b=x:0000007f\r\n"),
          "unsigned and x:");
    CHECK(is(line("t", "r=%r", 8, -8, 640, 0), "t r=8,-8,640,0\r\n"), "%r");
    CHECK(is(line("t", "i=%I u=%U", (const unsigned[]){ 1u, 0xffffffffu }, 2u,
                  (const unsigned[]){ 7u }, 1u), "t i=1,-1 u=7\r\n"), "%I %U");
    CHECK(is(line("t", "x=%X", (const unsigned[]){ 0xa5u }, 1u), "t x=x:000000a5\r\n"), "%X");
    CHECK(is(line("t", "p=%p", (const void *)(unsigned long)0x6c800000u), "t p=p:6c800000\r\n"),
          "%p");
}

TEST(floats_are_written_as_their_bits)
{
    unsigned nan[2] = { 0x7fc00001u, 0xff800000u };
    unsigned d[2] = { 0x00000000u, 0x3ff00000u };
    CHECK(is(line("t", "f=%f", 1.0), "t f=f:3f800000\r\n"), "1.0f");
    CHECK(isnt(line("t", "f=%f", 1.0), "t f=1.0\r\n"), "never a decimal");
    CHECK(is(line("t", "f=%f", -0.0), "t f=f:80000000\r\n"), "-0.0 keeps its sign");
    CHECK(is(line("t", "f=%f", 0.666), "t f=f:3f2a7efa\r\n"), "Quake II's 0.666 as a float");
    CHECK(is(line("t", "f=%F", nan, 2u), "t f=f:7fc00001,f:ff800000\r\n"), "NaN payloads by bits");
    CHECK(is(line("t", "d=%d", 1.0), "t d=d:3ff0000000000000\r\n"), "1.0 high word first");
    CHECK(isnt(line("t", "d=%d", 1.0), "t d=d:000000003ff00000\r\n"), "not low word first");
    CHECK(is(line("t", "d=%D", d, 1u), "t d=d:3ff0000000000000\r\n"), "%D pairs lo,hi");
}

TEST(words_quotes_and_lists)
{
    static char w201[202], w202[203];
    char want[300];
    memset(w201, 'w', 201);
    memset(w202, 'w', 202);
    CHECK(is(line("t", "s=%s", "src_alpha"), "t s=src_alpha\r\n"), "a word");
    CHECK(is(line("t", "s=%s", "r5+b5_bits3-4"), "t s=r5+b5_bits3-4\r\n"), "+ - _ in a word");
    CHECK(is(line("t", "s=%s", "a b"), "t s=\"a b\"\r\n"), "a space quotes");
    CHECK(is(line("t", "s=%s", "256x32"), "t s=\"256x32\"\r\n"), "a digit first quotes");
    CHECK(is(line("t", "s=%s", ""), "t s=\"\"\r\n"), "empty quotes");
    snprintf(want, sizeof want, "t s=%s\r\n", w201);
    CHECK(is(line("t", "s=%s", w201), want), "201 characters: a word");
    snprintf(want, sizeof want, "t s=\"%s\"\r\n", w202);
    CHECK(is(line("t", "s=%s", w202), want), "202 characters: quoted");
    CHECK(is(line("t", "q=%q", "a\\b\"c\x01\x7f\xff"), "t q=\"a\\\\b\\\"c\\x01\\x7f\\xff\"\r\n"),
          "escapes");
    CHECK(isnt(line("t", "q=%q", "\xff"), "t q=\"\\xFF\"\r\n"), "lower-case hex");
    CHECK(is(line("t", "q=%Q", "abcdef", 3u), "t q=\"abc\"\r\n"), "%Q stops at n");
    CHECK(is(line("t", "q=%Q", "ab\0cd", 5u), "t q=\"ab\"\r\n"), "%Q stops at a NUL");
    CHECK(is(line("t", "l=%L", "a,b.c,d-e"), "t l=a,b.c,d-e\r\n"), "a word list");
    CHECK(is(line("t", "l=%L", "a,b c"), "t l=\"a,b c\"\r\n"), "a list with a non-word quotes whole");
    CHECK(is(line("t", "l=%L", "Q21,Q13"), "t l=Q21,Q13\r\n"), "the casedef q list");
    CHECK(is(line("t", "l=%L x=1", ""), "t l= x=1\r\n"), "an empty list");
    CHECK(is(line("t", "h=%H g=%H", "\x00\xff", 2u, "", 0u), "t h=h:00ff g=h:\r\n"), "bytes");
}

TEST(md5_conversions)
{
    unsigned char d[16];
    {
        pf_md5 m;
        pf_md5_init(&m);
        pf_md5_update(&m, "abc", 3);
        pf_md5_final(&m, d);
    }
    CHECK(is(line("t", "m=%m", d), "t m=m:900150983cd24fb0d6963f7d28e17f72\r\n"), "%m");
    CHECK(is(line("t", "m=%M", "abc", 3u), "t m=m:900150983cd24fb0d6963f7d28e17f72\r\n"), "%M");
}

TEST(an_unknown_conversion_is_visible)
{
    CHECK(is(line("t", "a=%z b=%%"), "t a=BADFMT b=%\r\n"), "BADFMT");
    CHECK(isnt(line("t", "a=%z"), "t a=\r\n"), "never nothing");
    CHECK(is(line("MGLPROBE", "1"), "MGLPROBE 1\r\n"), "the header");
    CHECK(is(line("done", ""), "done\r\n"), "a tag alone");
}

TEST(a_line_that_does_not_fit_is_flagged_and_bounded)
{
    char small[16];
    pf_buf b;
    memset(small, 0x5a, sizeof small);
    pf_init(&b, small, 12);
    pf_s(&b, "0123456789abcdef");
    CHECK(b.overflow == 1, "overflow set");
    CHECK_EQ_U(b.len, 11);
    CHECK(small[11] == 0, "NUL kept in the last byte");
    CHECK((unsigned char)small[12] == 0x5a && (unsigned char)small[15] == 0x5a,
          "nothing written past the buffer");
    pf_init(&b, small, 12);
    pf_s(&b, "0123456789a");
    CHECK(b.overflow == 0, "exactly full is not an overflow");
}

MUNIT_MAIN("mglprobe results writer (probe_fmt.h)", {
    RUN(md5_matches_rfc1321_and_every_padding_boundary);
    RUN(enums_are_four_digits_and_more_only_when_needed);
    RUN(integers_and_hex);
    RUN(floats_are_written_as_their_bits);
    RUN(words_quotes_and_lists);
    RUN(md5_conversions);
    RUN(an_unknown_conversion_is_visible);
    RUN(a_line_that_does_not_fit_is_flagged_and_bounded);
})
