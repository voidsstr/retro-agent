/* test_minigl_log.c - TRUE-SOURCE test of voodoo-cleanroom/minigl/src/log.c and mem.c: mglx's
 * log, its formatter and its string and heap helpers (WP0 of
 * voodoo-cleanroom/docs/v2-minigl-plan.md, clean-room lane, 2026-12-22).
 *
 * mglx links no C runtime, so every module's log line goes through our own formatter, and a
 * run on .243 is judged by that log. Asserted, each against the value the bug would give:
 *   - %d of INT_MIN is -2147483648 (negating it as an int overflows) and %u of 0xffffffff is
 *     4294967295, not -1;
 *   - %05d of -42 is -0042 (the sign before the zeros, not 000-42);
 *   - %#x of 0 is 0, as C has it (not 0x0); %#06x of 255 is 0x00ff; %-8X pads with spaces;
 *   - with a precision the 0 flag is ignored: %05.3d of 7 is "  007" (not 00007); %.0d of 0
 *     writes nothing;
 *   - %p is eight upper-case digits, %s of NULL is (null), * takes the width and the
 *     precision from the arguments and a negative width left-justifies;
 *   - an unknown conversion is written as it stands (%y), a lone % at the end writes nothing;
 *   - a full buffer keeps cap - 1 characters and the terminator and returns what it wrote
 *     (4, not snprintf's 8); cap 0 writes nothing;
 *   - mgl_ftoa rounds half away from zero (2.5 gives 3 and -0.125 gives -0.13, not 2 and
 *     -0.12), carries a rounded fraction into the integer (0.999 gives 1.00, not 0.00),
 *     writes nan, inf and -inf, writes 2^32 and up as <m>e+<n>, and clamps decimals to 0..9;
 *   - mgl_strcpyn keeps cap - 1 characters; mgl_stricmp folds A-Z only; mgl_strlen(NULL) is 0;
 *   - the heap wrappers keep mgl_stats.heap_now and heap_peak, and refuse a size that would
 *     wrap with the header;
 *   - mgl_personality_pick: by exe name ignoring case and ".exe", never by prefix (hl2.exe
 *     is not Half-Life's 145), and MGLX_PERSONALITY wins only with a known id;
 *   - the log, each in a child process (the log's state is per process): the first line;
 *     a STUB logged once and counted every time; UNSUPPORTED once per (what, value); the
 *     no-context line; the summary lists every event with its count; a line cut at 1023
 *     characters ends in "..."; under MGLX_LOG_MAX ordinary lines stop at the soft cap with
 *     one "truncated" line while "!!!" lines go on, and the log ends with one "log full"
 *     line inside the cap; MGLX_STRICT=1 logs, summarises, closes and calls the exit hook
 *     with 3; MGLX_LOG=off writes nothing and still counts.
 * The DLL build of the same code runs in tests/python/test_minigl_build.py's PE harness.
 */
#define _POSIX_C_SOURCE 200809L
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "munit.h"

#include "../../voodoo-cleanroom/minigl/src/mem.c"
#include "../../voodoo-cleanroom/minigl/src/log.c"

static char g_buf[2048];

static const char *fmt(const char *f, ...)
{
    va_list ap;
    va_start(ap, f);
    mgl_vfmt(g_buf, (int)sizeof g_buf, f, ap);
    va_end(ap);
    return g_buf;
}

/* mgl_vfmt with no format attribute, for a NULL format */
static int fmtn(char *dst, int cap, const char *f, ...)
{
    va_list ap;
    int n;
    va_start(ap, f);
    n = mgl_vfmt(dst, cap, f, ap);
    va_end(ap);
    return n;
}

static int is(const char *got, const char *want)
{
    if (strcmp(got, want) == 0)
        return 1;
    fprintf(stderr, "    got  [%s]\n    want [%s]\n", got, want);
    return 0;
}

static int isnt(const char *got, const char *bad)
{
    if (strcmp(got, bad) != 0)
        return 1;
    fprintf(stderr, "    got the buggy value [%s]\n", got);
    return 0;
}

static const char *ftoa(double v, int decimals)
{
    mgl_ftoa(g_buf, (int)sizeof g_buf, v, decimals);
    return g_buf;
}

/* ---- the formatter ------------------------------------------------------------------------- */
TEST(fmt_integers)
{
    CHECK(is(fmt("%d", INT_MIN), "-2147483648"), "INT_MIN");
    CHECK(is(fmt("%i|%d", 0, -1), "0|-1"), "0 and -1");
    CHECK(is(fmt("%u", 0xffffffffu), "4294967295"), "%u of 0xffffffff");
    CHECK(isnt(g_buf, "-1"), "%u is not signed");
    CHECK(is(fmt("%5d|%-5d|", -42, -42), "  -42|-42  |"), "width");
    CHECK(is(fmt("%05d", -42), "-0042"), "zero padding after the sign");
    CHECK(isnt(g_buf, "000-42"), "the sign is not padded over");
    CHECK(is(fmt("%x %X", 0xdeadbeefu, 0xdeadbeefu), "deadbeef DEADBEEF"), "hex");
    CHECK(is(fmt("%#x|%#X|%#x", 255u, 255u, 0u), "0xff|0XFF|0"), "the # prefix, none for 0");
    CHECK(isnt(g_buf, "0xff|0XFF|0x0"), "%#x of 0");
    CHECK(is(fmt("%#06x", 255u), "0x00ff"), "zeros after the prefix");
    CHECK(is(fmt("%08X|%-8X|", 0xbeefu, 0xbeefu), "0000BEEF|BEEF    |"), "0 and - flags");
    CHECK(is(fmt("%.3d|%5.3d|%05.3d", 7, 7, 7), "007|  007|  007"), "precision");
    CHECK(isnt(g_buf, "007|  007|00007"), "the 0 flag is ignored with a precision");
    CHECK(is(fmt("[%.0d]", 0), "[]"), "%.0d of 0 writes nothing");
    CHECK(is(fmt("%04x", 0x1234u), "1234"), "a width the digits already fill");
    CHECK(is(fmt("%lu %hd", 5u, 6), "5 6"), "l and h are ignored");
}

TEST(fmt_other_conversions)
{
    CHECK(is(fmt("%p", (void *)(size_t)0x1234u), "00001234"), "%p: eight upper-case digits");
    CHECK(is(fmt("%p", (void *)(size_t)0x6c80abcdu), "6C80ABCD"), "%p upper case");
    CHECK(is(fmt("%s|%5s|%-5s|%.2s", "abc", "abc", "abc", "abc"), "abc|  abc|abc  |ab"), "%s");
    CHECK(is(fmt("%s", (const char *)0), "(null)"), "%s of NULL");
    CHECK(is(fmt("%c%3c%-3c|", 'a', 'b', 'c'), "a  bc  |"), "%c");
    CHECK(is(fmt("%*d|%*d|%.*s", 5, 42, -5, 42, 2, "xyz"), "   42|42   |xy"), "* arguments");
    CHECK(is(fmt("100%% %y"), "100% %y"), "%% and an unknown conversion");
    CHECK(is(fmt("end %"), "end "), "a lone % at the end");
}

TEST(fmt_buffer_limits)
{
    char b[8];
    int n;
    memset(b, 'Z', sizeof b);
    n = mgl_fmt(b, 5, "%s", "abcdefgh");
    CHECK_EQ_I(n, 4);
    CHECK(n != 8, "returns what it wrote, not what it would have written");
    CHECK(is(b, "abcd"), "cap - 1 characters and the terminator");
    CHECK(b[5] == 'Z', "nothing past cap");
    memset(b, 'Z', sizeof b);
    CHECK_EQ_I(mgl_fmt(b, 1, "%d", 12345), 0);
    CHECK(b[0] == 0 && b[1] == 'Z', "cap 1: the terminator only");
    memset(b, 'Z', sizeof b);
    CHECK_EQ_I(mgl_fmt(b, 0, "%d", 12345), 0);
    CHECK(b[0] == 'Z', "cap 0 writes nothing");
    CHECK_EQ_I(fmtn(b, 8, 0), 7);
    CHECK(is(b, "(null f"), "a NULL format");
}

TEST(ftoa_rounding_and_ranges)
{
    CHECK(is(ftoa(1.5, 2), "1.50"), "1.5");
    CHECK(is(ftoa(2.5, 0), "3"), "half away from zero");
    CHECK(isnt(g_buf, "2"), "not to even");
    CHECK(is(ftoa(-0.125, 2), "-0.13"), "-0.125");
    CHECK(isnt(g_buf, "-0.12"), "not to even, negative");
    CHECK(is(ftoa(0.999, 2), "1.00"), "a carry into the integer");
    CHECK(isnt(g_buf, "0.00"), "the carry is not lost");
    CHECK(is(ftoa(169.83, 3), "169.830"), "the alpha reference case");
    CHECK(is(ftoa(0.0, 3), "0.000"), "zero");
    CHECK(is(ftoa(-0.0, 1), "0.0"), "minus zero");
    CHECK(is(ftoa(NAN, 2), "nan"), "nan");
    CHECK(is(ftoa(INFINITY, 2), "inf"), "inf");
    CHECK(is(ftoa(-INFINITY, 2), "-inf"), "-inf");
    CHECK(is(ftoa(4294967294.0, 0), "4294967294"), "the largest plain integer");
    CHECK(is(ftoa(1e10, 0), "1000000000e+1"), "2^32 and up");
    CHECK(is(ftoa(4294967296.0, 0), "429496730e+1"), "2^32 rounds in the mantissa");
    CHECK(is(ftoa(1.0, 12), "1.000000000"), "decimals clamp to 9");
    CHECK(is(ftoa(2.5, -1), "3"), "decimals clamp to 0");
    mgl_ftoa(g_buf, 4, 123.456, 2);
    CHECK(is(g_buf, "123"), "a short buffer");
}

/* ---- strings and the heap -------------------------------------------------------------------- */
TEST(string_helpers)
{
    char b[8];
    memset(b, 'Z', sizeof b);
    CHECK_EQ_I(mgl_strcpyn(b, 4, "abcdef"), 3);
    CHECK(is(b, "abc") && b[4] == 'Z', "mgl_strcpyn keeps cap - 1");
    CHECK_EQ_I(mgl_strcpyn(b, 8, 0), 0);
    CHECK(b[0] == 0, "a NULL source gives an empty string");
    b[0] = 'Q';
    CHECK_EQ_I(mgl_strcpyn(b, 0, "x"), 0);
    CHECK(b[0] == 'Q', "cap 0 touches nothing");
    CHECK_EQ_I(mgl_strlen(0), 0);
    CHECK_EQ_I(mgl_strlen("quake2"), 6);
    CHECK_EQ_I(mgl_stricmp("OFF", "off"), 0);
    CHECK(mgl_stricmp("off", "offx") < 0 && mgl_stricmp("b", "A") > 0, "mgl_stricmp order");
    CHECK(mgl_stricmp("[", "{") != 0, "only A-Z fold ('[' is not '{')");
    CHECK(mgl_strcmp("abc", "abd") < 0 && mgl_strcmp("abc", "abc") == 0, "mgl_strcmp");
    CHECK(mgl_strcmp("a", "A") != 0, "mgl_strcmp is case-sensitive");
    CHECK(mgl_strcmp("\xe9", "a") > 0, "mgl_strcmp compares unsigned bytes");
}

TEST(heap_accounting)
{
    unsigned char *a, *b;
    FxU32 now = mgl_stats.heap_now, peak;
    int i, zero = 1;
    a = (unsigned char *)mgl_alloc(100);
    b = (unsigned char *)mgl_zalloc(1000);
    CHECK(a && b, "allocations");
    for (i = 0; b && i < 1000; i++)
        zero &= b[i] == 0;
    CHECK(zero, "mgl_zalloc zeroes");
    CHECK(((size_t)a & 7u) == 0 && ((size_t)b & 7u) == 0, "8-byte aligned");
    CHECK_EQ_U(mgl_stats.heap_now, now + 1100u);
    peak = mgl_stats.heap_peak;
    CHECK(peak >= now + 1100u, "the peak");
    mgl_free(a);
    mgl_free(b);
    mgl_free(0);
    CHECK_EQ_U(mgl_stats.heap_now, now);
    CHECK_EQ_U(mgl_stats.heap_peak, peak);
}

TEST(personality_by_exe)
{
    CHECK_EQ_I(mgl_personality_pick("quake2.exe", 0), 332);
    CHECK_EQ_I(mgl_personality_pick("glquake", 0), 332);
    CHECK_EQ_I(mgl_personality_pick("SiN.EXE", 0), 226);          /* case ignored */
    CHECK_EQ_I(mgl_personality_pick("KINGPIN", 0), 148);
    CHECK_EQ_I(mgl_personality_pick("hl.exe", 0), 145);
    CHECK_EQ_I(mgl_personality_pick("hl2.exe", 0), 332);         /* a prefix gives 145 */
    CHECK_EQ_I(mgl_personality_pick("sin.exe.bak", 0), 332);     /* not 226 */
    CHECK_EQ_I(mgl_personality_pick("sin.ex", 0), 332);
    CHECK_EQ_I(mgl_personality_pick(0, 0), 332);
    CHECK_EQ_I(mgl_personality_pick("quake2.exe", 148), 148);    /* MGLX_PERSONALITY */
    CHECK_EQ_I(mgl_personality_pick("kingpin.exe", 999), 148);   /* unknown: by exe */
}

/* ---- the log, one process per scenario ------------------------------------------------------- */
#define MAXLINES 256
static char  g_line[MAXLINES][1100];
static int   g_len[MAXLINES];
static int   g_lines;
static long  g_bytes;
static int   g_exit_calls, g_exit_code;
static const char *g_env[8][2];

static void sink(const char *line, int len)
{
    if (g_lines < MAXLINES) {
        memcpy(g_line[g_lines], line, (size_t)len);
        g_line[g_lines][len] = 0;
        g_len[g_lines] = len;
    }
    g_lines++;
    g_bytes += len + 2;
}

static const char *fake_getenv(const char *name)
{
    int i;
    for (i = 0; i < 8 && g_env[i][0]; i++)
        if (strcmp(g_env[i][0], name) == 0)
            return g_env[i][1];
    return 0;
}

static void fake_exit(int code)
{
    g_exit_calls++;
    g_exit_code = code;
}

static void log_setup(const char *n1, const char *v1, const char *n2, const char *v2)
{
    memset(g_env, 0, sizeof g_env);
    g_env[0][0] = n1, g_env[0][1] = v1;
    g_env[1][0] = n2, g_env[1][1] = v2;
    memset(&mgl_stats, 0, sizeof mgl_stats);   /* the parent's heap test */
    mgl_host_sink = sink;
    mgl_host_getenv = fake_getenv;
    mgl_host_exit = fake_exit;
}

static int line_is(int i, const char *want)
{
    if (i < g_lines && i < MAXLINES && strcmp(g_line[i], want) == 0)
        return 1;
    fprintf(stderr, "    line %d: got [%s]\n             want [%s]\n", i,
            i < g_lines && i < MAXLINES ? g_line[i] : "(none)", want);
    return 0;
}

static int count_lines(const char *prefix)
{
    int i, n = 0;
    for (i = 0; i < g_lines && i < MAXLINES; i++)
        n += strncmp(g_line[i], prefix, strlen(prefix)) == 0;
    return n;
}

/* fn in a child: the log's state starts fresh there. 0 = every check in it passed. */
static int in_child(void (*fn)(void))
{
    pid_t pid;
    int status = 0;
    fflush(stdout);
    fflush(stderr);
    pid = fork();
    if (pid == 0) {
        munit_fails = 0;
        fn();
        fflush(stderr);
        _exit(munit_fails ? 1 : 0);
    }
    if (pid < 0 || waitpid(pid, &status, 0) != pid)
        return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -2;
}

static void scn_basic(void)
{
    static char longline[1500];
    int i;
    log_setup(0, 0, 0, 0);
    for (i = 0; i < 3; i++)
        mgl_stub("glFoo");
    mgl_unsupported("glBar mode", 0x1234);
    mgl_unsupported("glBar mode", 0x1234);
    mgl_unsupported("glBar mode", 5);
    mgl_nocontext("glBaz");
    mgl_nocontext("glBaz");
    mgl_log("plain %d %s", 7, "x");
    memset(longline, 'x', sizeof longline - 1);
    mgl_log("%s", longline);
    mgl_summary("detach");
    CHECK(line_is(0, "mglx 0.1.0 nogit nodate personality=332 exe=host"), "the first line");
    CHECK(line_is(1, "dll (unknown), log mglx.log, log_max 262144"), "the second line");
    CHECK(line_is(2, "!!! STUB glFoo"), "the first stub call is logged");
    CHECK(line_is(3, "!!! UNSUPPORTED glBar mode 0x1234"), "unsupported, hex");
    CHECK(line_is(4, "!!! UNSUPPORTED glBar mode 0x0005"), "another value logs again");
    CHECK(line_is(5, "!!! UNSUPPORTED glBaz without a current context"), "no context");
    CHECK(line_is(6, "plain 7 x"), "an ordinary line");
    CHECK_EQ_I(g_len[7], 1023);
    CHECK(strncmp(g_line[7], "xxx", 3) == 0 && strcmp(g_line[7] + 1020, "...") == 0,
          "a cut line ends in ...");
    CHECK(line_is(8, "summary detach: stubs=3 unsupported=5"), "the summary counts");
    CHECK(line_is(9, "!!! STUB glFoo: 3 call(s)"), "the stub's count");
    CHECK(line_is(10, "!!! UNSUPPORTED glBar mode 0x1234: 2 time(s)"), "per value");
    CHECK(line_is(11, "!!! UNSUPPORTED glBar mode 0x0005: 1 time(s)"), "per value");
    CHECK(line_is(12, "!!! UNSUPPORTED glBaz without a current context: 2 call(s)"), "nocontext");
    CHECK_EQ_I(g_lines, 13);
    CHECK_EQ_I(count_lines("!!! STUB glFoo"), 2);   /* the first call and the summary */
    CHECK_EQ_U(mgl_stats.stubs, 3);
    CHECK_EQ_I(g_exit_calls, 0);
}

static void scn_env(void)
{
    log_setup("MGLX_PERSONALITY", "226", "MGLX_LOG", "C:\\x\\my.log");
    mgl_log("hello");
    CHECK(line_is(0, "mglx 0.1.0 nogit nodate personality=226 exe=host"), "MGLX_PERSONALITY");
    CHECK(line_is(1, "dll (unknown), log C:\\x\\my.log, log_max 262144"), "MGLX_LOG");
    CHECK(line_is(2, "hello"), "the line");
    CHECK_EQ_I(g_lines, 3);
}

static void scn_badswitch(void)
{
    log_setup("MGLX_PERSONALITY", "999", "MGLX_LOG_MAX", "100");
    mgl_log("hello");
    CHECK(line_is(0, "mglx 0.1.0 nogit nodate personality=332 exe=host"), "999 is no id");
    CHECK(line_is(1, "dll (unknown), log mglx.log, log_max 4096"), "a cap under 4096 is 4096");
    CHECK(line_is(2, "!!! UNSUPPORTED MGLX_LOG_MAX 0x0000"), "the bad cap is reported");
    CHECK(line_is(3, "!!! UNSUPPORTED MGLX_PERSONALITY 0x0000"), "the bad personality too");
    CHECK(line_is(4, "hello"), "then the line");
}

static void scn_cap(void)
{
    char pad[80];
    int i, trunc = -1, full = -1, last_plain = -1, bang_after = 0;
    long at = 0;
    log_setup("MGLX_LOG_MAX", "4096", 0, 0);
    memset(pad, 'p', 50);
    pad[50] = 0;
    for (i = 0; i < 100; i++)
        mgl_log("plain %03d %s", i, pad);
    for (i = 0; i < 100; i++)
        mgl_log("!!! bang %03d %s", i, pad);
    mgl_summary("detach");
    CHECK(g_bytes <= 4096, "the file stays inside MGLX_LOG_MAX");
    for (i = 0; i < g_lines && i < MAXLINES; i++) {
        const char *s = g_line[i];
        if (strncmp(s, "plain ", 6) == 0) {
            last_plain = i;
            CHECK(at + g_len[i] + 2 <= 2048, "ordinary lines stop at the soft cap (4096 - 2048)");
        }
        if (strncmp(s, "!!! log truncated at ", 21) == 0) {
            char want[160];
            CHECK(trunc < 0, "one truncation line");
            trunc = i;
            snprintf(want, sizeof want, "!!! log truncated at %ld bytes (MGLX_LOG_MAX 4096): "
                     "later ordinary lines dropped", at);
            CHECK(is(s, want), "the truncation line names its offset");
        }
        if (trunc >= 0 && strncmp(s, "!!! bang ", 9) == 0)
            bang_after++;
        if (strncmp(s, "!!! log full at ", 16) == 0) {
            char want[160];
            full = i;
            snprintf(want, sizeof want, "!!! log full at %ld bytes (MGLX_LOG_MAX 4096): later "
                     "lines dropped", at);
            CHECK(is(s, want), "the full line names its offset");
        }
        at += g_len[i] + 2;
    }
    CHECK(last_plain > 0 && trunc == last_plain + 1, "the truncation line follows the last one");
    CHECK(bang_after > 20, "!!! lines go on past the soft cap");
    CHECK(full == g_lines - 1, "the log ends with its full line");
    CHECK(count_lines("summary") == 0, "the summary did not fit, and the full line says so");
    CHECK_EQ_I(count_lines("!!! log full"), 1);
}

static void scn_strict(void)
{
    log_setup("MGLX_STRICT", "1", 0, 0);
    mgl_stub("glFoo");
    CHECK_EQ_I(g_exit_calls, 1);
    CHECK_EQ_I(g_exit_code, 3);
    CHECK(line_is(2, "!!! STUB glFoo"), "the stub");
    CHECK(line_is(3, "!!! MGLX_STRICT=1: ending the process with exit code 3"), "the reason");
    CHECK(line_is(4, "summary MGLX_STRICT: stubs=1"), "the summary");
    CHECK(line_is(5, "!!! STUB glFoo: 1 call(s)"), "its count");
    CHECK_EQ_I(g_lines, 6);
    mgl_stub("glQux");                     /* the log is closed: nothing more is written */
    CHECK_EQ_I(g_lines, 6);
    CHECK_EQ_U(mgl_stats.stubs, 2);
}

static void scn_alloc_refused(void)
{
    void *p;
    log_setup(0, 0, 0, 0);
    p = mgl_alloc(0xfffffff8u);          /* + the 8-byte header would wrap to 0 */
    CHECK(p == 0, "a size that wraps is refused");
    CHECK_EQ_U(mgl_stats.heap_now, 0);
    CHECK(line_is(2, "!!! UNSUPPORTED mgl_alloc size 0xfffffff8"), "and logged");
}

static void scn_off(void)
{
    log_setup("MGLX_LOG", "OFF", 0, 0);
    mgl_stub("glFoo");
    mgl_log("!!! nothing");
    mgl_summary("detach");
    CHECK_EQ_I(g_lines, 0);
    CHECK_EQ_U(mgl_stats.stubs, 1);
}

TEST(log_lines_stubs_and_summary)  { CHECK_EQ_I(in_child(scn_basic), 0); }
TEST(log_switches)                 { CHECK_EQ_I(in_child(scn_env), 0); }
TEST(log_bad_switches)             { CHECK_EQ_I(in_child(scn_badswitch), 0); }
TEST(log_cap_soft_and_hard)        { CHECK_EQ_I(in_child(scn_cap), 0); }
TEST(log_strict)                   { CHECK_EQ_I(in_child(scn_strict), 0); }
TEST(log_off)                      { CHECK_EQ_I(in_child(scn_off), 0); }
TEST(heap_refuses_a_wrapping_size) { CHECK_EQ_I(in_child(scn_alloc_refused), 0); }

MUNIT_MAIN("minigl log.c + mem.c (mglx WP0)", {
    RUN(fmt_integers);
    RUN(fmt_other_conversions);
    RUN(fmt_buffer_limits);
    RUN(ftoa_rounding_and_ranges);
    RUN(string_helpers);
    RUN(heap_accounting);
    RUN(personality_by_exe);
    RUN(log_lines_stubs_and_summary);
    RUN(log_switches);
    RUN(log_bad_switches);
    RUN(log_cap_soft_and_hard);
    RUN(log_strict);
    RUN(log_off);
    RUN(heap_refuses_a_wrapping_size);
})
