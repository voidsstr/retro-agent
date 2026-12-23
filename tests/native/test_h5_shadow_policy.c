/* test_h5_shadow_policy.c
 *
 * OUR h5 (Voodoo 4/5) Glide's shadow command FIFO, FX_GLIDE_SHADOWFIFO (phase P1) - fork
 * voidsstr/retro3dfx-glide, branch retro3dfx-094m-shadow. Clean-room lane, NOT the vintage
 * retro-3dfx Glide. Design: voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md, 9.1 and 9.3.
 *
 * This compiles the TRUE policy header glide3x/h5/glide3/src/h5shadow.h with H5SHADOW_IMPL -
 * the Win32-free half that shadowfifo.c compiles into the DLL - and checks every rule in it:
 *  (a) the switch: unset, empty and 0 in any spelling are OFF (requested 0); 2 and 3 arm;
 *      1 (the trickle, P2) and anything else are requested and refused; the knobs parse as
 *      decimal or 0x hex with nothing after them, round down to whole 64-byte lines, and a
 *      knob that does not parse keeps its default AND says so (badKnob);
 *  (b) the eligibility test: each refusal alone, the order (first match), armed when all hold;
 *  (c) the cap: h5sfCapEnd never copies past fifoPtr, never moves copyPtr back, ends on a
 *      line, leaves less than keep + a line behind (so within the cap), copies everything
 *      when keep is 0, nothing while the backlog is within the cap; h5sfCapMax keeps
 *      cap + 2 packets inside the ring (design 4.5) and cap + a packet inside the alias window;
 *  (d) the alias window: a drain when backlog + packet would pass it, a disarm when the
 *      packet alone is larger; h5sfViews covers the ring plus the guard view;
 *  (e) the log line the gate judges: its fields in order, sites against forced bytes, empty
 *      drain types left out, names by index, safe truncation, CRLF.
 *
 * The header lives in the fork clone under voodoo-cleanroom/build/ (gitignored). The python
 * driver tests/python/test_h5_shadow_policy.py compiles this file against the header taken
 * from the PINNED commit with `git show` (-DH5SHADOW_HEADER=...) and breaks each rule in turn;
 * run_all.sh compiles it against a clone's working tree. With no header it SKIPS loudly - it
 * does not pass.
 */
#include <string.h>
#include <stdlib.h>
#include "munit.h"

#if defined(H5SHADOW_HEADER) && !defined(H5SHADOW_TEST_NO_HEADER)
#  define H5SHADOW_IMPL
#  include H5SHADOW_HEADER
#  define HAVE_H5SHADOW 1
#elif defined(__has_include) && !defined(H5SHADOW_TEST_NO_HEADER)
#  if __has_include("../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5shadow.h")
#    define H5SHADOW_IMPL
#    include "../../voodoo-cleanroom/build/retro3dfx-glide/glide3x/h5/glide3/src/h5shadow.h"
#    define HAVE_H5SHADOW 1
#  elif __has_include("../../voodoo-cleanroom/build/cand-shadow/build/retro3dfx-glide/glide3x/h5/glide3/src/h5shadow.h")
#    define H5SHADOW_IMPL
#    include "../../voodoo-cleanroom/build/cand-shadow/build/retro3dfx-glide/glide3x/h5/glide3/src/h5shadow.h"
#    define HAVE_H5SHADOW 1
#  endif
#endif

#ifndef HAVE_H5SHADOW
int main(void)
{
    (void)munit_fails; (void)munit_total_fails; (void)munit_total_tests;
    printf("== h5 Glide shadow FIFO policy (h5shadow.h) ==\n");
    printf("  [SKIP] no fork clone with glide3x/h5/glide3/src/h5shadow.h (branch retro3dfx-094m-shadow)\n"
           "         under voodoo-cleanroom/build/ - the shadow FIFO's switch, refusals, cap and log\n"
           "         line were NOT checked. tests/python/test_h5_shadow_policy.py runs them from git.\n");
    return 0;
}
#else

#define LINE H5SF_LINE

/* ---- (a) the switch and its knobs -------------------------------------------------------- */

static h5sf_cfg cfg_of(const char *mode, const char *slice, const char *cap, const char *alias)
{
    h5sf_cfg c;
    memset(&c, 0xA5, sizeof(c));            /* every field must be written */
    h5sfConfigure(&c, mode, slice, cap, alias);
    return c;
}

TEST(parse_numbers)
{
    unsigned long v = 7;
    CHECK(h5sfParseU("0", &v) && v == 0, "0");
    CHECK(h5sfParseU("16384", &v) && v == 16384, "decimal");
    CHECK(h5sfParseU("0x4000", &v) && v == 16384, "0x hex");
    CHECK(h5sfParseU("0X40", &v) && v == 64, "0X hex");
    CHECK(h5sfParseU("0xfF", &v) && v == 255, "hex digits of both cases");
    CHECK(h5sfParseU("4294967295", &v) && v == 4294967295ul, "the largest 32-bit value");
    v = 7;
    CHECK(!h5sfParseU("4294967296", &v) && v == 7, "a 33-bit value is refused, the output untouched");
    CHECK(!h5sfParseU("0x100000000", &v), "a 33-bit hex value is refused");
    CHECK(!h5sfParseU("", &v), "empty");
    CHECK(!h5sfParseU(NULL, &v), "NULL");
    CHECK(!h5sfParseU("0x", &v), "0x with no digits");
    CHECK(!h5sfParseU("12a", &v), "a letter after decimal digits");
    CHECK(!h5sfParseU("ff", &v), "hex digits with no 0x");
    CHECK(!h5sfParseU("-1", &v), "a sign");
    CHECK(!h5sfParseU(" 1", &v), "a leading blank");
    CHECK(!h5sfParseU("1 ", &v), "a trailing blank (a registry value with a space)");
}

TEST(switch_values)
{
    static const char *const offs[] = { NULL, "", "0", "00", "0x0", "0X00" };
    unsigned i;
    for (i = 0; i < sizeof(offs) / sizeof(*offs); i++) {
        h5sf_cfg c = cfg_of(offs[i], NULL, NULL, NULL);
        CHECK(c.requested == 0, "unset, empty and every spelling of 0 are OFF");
        CHECK_EQ_I(c.mode, 0);
    }
    {
        h5sf_cfg c = cfg_of("2", NULL, NULL, NULL);
        CHECK(c.requested == 1 && c.mode == 2, "2 is the shadow");
        c = cfg_of("3", NULL, NULL, NULL);
        CHECK(c.requested == 1 && c.mode == 3, "3 is the bisect mode");
        c = cfg_of("0x3", NULL, NULL, NULL);
        CHECK(c.requested == 1 && c.mode == 3, "0x3 is 3");
        c = cfg_of("1", NULL, NULL, NULL);
        CHECK(c.requested == 1 && c.mode == 1, "1 is requested (and refused: P2)");
    }
    {
        static const char *const bad[] = { "4", "9", "x", "2 ", " 2", "-2", "two", "0x", "4294967296" };
        for (i = 0; i < sizeof(bad) / sizeof(*bad); i++) {
            h5sf_cfg c = cfg_of(bad[i], NULL, NULL, NULL);
            CHECK(c.requested == 1, "a value that is not 0-3 is requested ...");
            CHECK(c.mode == -1, "... with mode -1 (refused as badvalue, never armed)");
        }
    }
}

TEST(knob_defaults_and_rounding)
{
    h5sf_cfg c = cfg_of("2", NULL, NULL, NULL);
    CHECK_EQ_U(c.cap, 16384);
    CHECK_EQ_U(c.slice, 896);
    CHECK_EQ_I(c.alias, 1);
    CHECK_EQ_I(c.badKnob, 0);
    CHECK_EQ_U(H5SF_DEF_CAP % LINE, 0);
    CHECK_EQ_U(H5SF_DEF_SLICE % LINE, 0);
    c = cfg_of("2", "", "", "");
    CHECK(c.cap == 16384 && c.slice == 896 && c.alias == 1 && !c.badKnob, "empty knobs are absent");
    c = cfg_of("2", "100", "1000", "0");
    CHECK_EQ_U(c.cap, 960);                  /* whole lines, rounded down */
    CHECK_EQ_U(c.slice, 64);
    CHECK_EQ_I(c.alias, 0);
    CHECK_EQ_I(c.badKnob, 0);
    c = cfg_of("2", "0x380", "0x8000", "1");
    CHECK(c.cap == 0x8000 && c.slice == 0x380 && c.alias == 1, "hex knobs");
    c = cfg_of("2", "63", "63", NULL);
    CHECK(c.cap == 0 && c.slice == 0, "under a line rounds to 0 (the arm clamps the slice up)");
}

TEST(bad_knobs_keep_defaults_and_say_so)
{
    h5sf_cfg c = cfg_of("2", NULL, "16k", NULL);
    CHECK(c.cap == 16384 && c.badKnob == 1, "a cap that does not parse: default, badKnob");
    c = cfg_of("2", "1 ", NULL, NULL);
    CHECK(c.slice == 896 && c.badKnob == 1, "a slice that does not parse: default, badKnob");
    c = cfg_of("2", NULL, NULL, "2");
    CHECK(c.alias == 1 && c.badKnob == 1, "ALIAS is 0 or 1 only");
    c = cfg_of("2", NULL, NULL, "yes");
    CHECK(c.alias == 1 && c.badKnob == 1, "ALIAS=yes is not 1");
    c = cfg_of(NULL, NULL, "junk", NULL);
    CHECK(c.requested == 0 && c.badKnob == 1, "knobs parse even when off (nothing reads them then)");
}

/* ---- (b) eligibility ----------------------------------------------------------------------- */

static h5sf_env env_ok(void)
{
    h5sf_env e;
    e.cTriSetup = 1; e.windowed = 0; e.autoBump = 1; e.pixelSample = 1; e.aaf = 0; e.noHW = 0;
    e.fenceLimit = 0x10000; e.fifoSize = 0xff000ul; e.cardStart = 0x18000ul + 0x08000000ul;
    return e;
}

TEST(refusals_alone)
{
    h5sf_cfg c = cfg_of("2", NULL, NULL, NULL);
    h5sf_env e = env_ok();
    CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_NONE);
    c = cfg_of("3", NULL, NULL, NULL);
    CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_NONE);
    c = cfg_of("1", NULL, NULL, NULL);   CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_TRICKLE);
    c = cfg_of("7", NULL, NULL, NULL);   CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_BADVALUE);
    c.mode = 0;                          /* never requested so (any 0 is off), refused all the same */
    CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_BADVALUE);
    c = cfg_of("2", NULL, NULL, NULL);
    e = env_ok(); e.cTriSetup = 0;       CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_ASM);
    e = env_ok(); e.windowed = 1;        CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_WINDOWED);
    e = env_ok(); e.autoBump = 0;        CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_BUMP);
    e = env_ok(); e.pixelSample = 2;     CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_AA);
    e = env_ok(); e.pixelSample = 4;     CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_AA);
    e = env_ok(); e.pixelSample = 0;     CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_AA);
    e = env_ok(); e.aaf = 1;             CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_AAF);
    e = env_ok(); e.noHW = 1;            CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_NOHW);
    e = env_ok(); e.fenceLimit = 0;      CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_FENCE);
    e = env_ok(); e.fenceLimit = (long) (-2147483647L - 1L);
    CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_FENCE);       /* FIFOSTAT (or another context) holds it */
    e = env_ok(); e.fifoSize = 2 * H5SF_WINDOW - LINE;   CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_FIFO);
    e = env_ok(); e.fifoSize = 2 * H5SF_WINDOW;          CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_NONE);
    e = env_ok(); e.fifoSize = 0xff000ul + 4;            CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_FIFO);
    e = env_ok(); e.cardStart += 32;                     CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_FIFO);
}

TEST(refusal_order_is_first_match)
{
    h5sf_cfg c = cfg_of("1", NULL, NULL, NULL);
    h5sf_env e = env_ok();
    e.cTriSetup = 0; e.windowed = 1; e.autoBump = 0; e.pixelSample = 2; e.aaf = 1; e.noHW = 1;
    e.fenceLimit = 0; e.fifoSize = 4;
    CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_TRICKLE);
    c = cfg_of("2", NULL, NULL, NULL);
    CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_ASM);
    e.cTriSetup = 1;  CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_WINDOWED);
    e.windowed = 0;   CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_BUMP);
    e.autoBump = 1;   CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_AA);
    e.pixelSample = 1; CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_AAF);
    e.aaf = 0;        CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_NOHW);
    e.noHW = 0;       CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_FENCE);
    e.fenceLimit = 1; CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_FIFO);
    e.fifoSize = 0xff000ul; CHECK_EQ_I(h5sfRefusal(&c, &e), H5SF_R_NONE);
}

/* ---- (c) the cap -------------------------------------------------------------------------- */

static unsigned long rng = 12345u;
static unsigned long rnd(unsigned long n)
{
    rng = rng * 1103515245ul + 12345ul;
    return (unsigned long) ((rng >> 8) % (n ? n : 1));
}

TEST(cap_end_rules)
{
    const unsigned long base = 0x10000000ul;          /* a line-aligned mirror */
    unsigned long n;
    /* within the cap: nothing moves */
    CHECK_EQ_U(h5sfCapEnd(base, base + 16384, 16384, 15488), base);
    CHECK_EQ_U(h5sfCapEnd(base + 4, base + 4, 16384, 15488), base + 4);
    /* one dword over: copy down to the last line that leaves keep */
    CHECK_EQ_U(h5sfCapEnd(base, base + 16388, 16384, 15488), (base + 16388 - 15488) & ~(LINE - 1));
    /* keep 0: everything */
    CHECK_EQ_U(h5sfCapEnd(base, base + 100, 64, 0), base + 100);
    CHECK_EQ_U(h5sfCapEnd(base, base + 64, 64, 0), base);
    /* keep larger than the backlog's line-rounded end: never moves back */
    CHECK_EQ_U(h5sfCapEnd(base + 60, base + 200, 128, 100), base + 64);
    CHECK_EQ_U(h5sfCapEnd(base + 70, base + 200, 128, 100), base + 70);
    for (n = 0; n < 200000; n++) {
        const unsigned long copy = base + 4 * rnd(1 << 18);
        const unsigned long fp = copy + 4 * rnd(1 << 15);
        const unsigned long cap = LINE * rnd(600);
        unsigned long slice = LINE * (1 + rnd(40));
        const unsigned long keep = (cap > slice) ? cap - slice : 0;
        const unsigned long end = h5sfCapEnd(copy, fp, cap, keep);
        if (end < copy || end > fp) { CHECK(0, "the cap's copy end is outside [copyPtr, fifoPtr]"); break; }
        if (fp - copy <= cap && end != copy) { CHECK(0, "the cap copied while the backlog was within it"); break; }
        if (fp - copy > cap) {
            if (!keep && end != fp) { CHECK(0, "keep 0 must copy everything"); break; }
            if (keep && end != copy && (end & (LINE - 1))) { CHECK(0, "the cap's copy ends off a line"); break; }
            if (fp - end >= keep + LINE && end != copy) { CHECK(0, "the cap left more than keep + a line"); break; }
            if (fp - end > cap && end != copy) { CHECK(0, "the cap left more than the cap"); break; }
            if (keep && fp - end < keep && end != copy) { CHECK(0, "the cap copied into the slice's lead"); break; }
        }
    }
}

TEST(cap_max_and_views)
{
    /* .124's ring: 0xff000 bytes. Plain: half the ring; aliased: half the window. */
    CHECK_EQ_U(h5sfCapMax(0xff000ul, 0), 0x7f800ul);
    CHECK_EQ_U(h5sfCapMax(0xff000ul, H5SF_WINDOW), H5SF_WINDOW / 2);
    CHECK_EQ_U(h5sfCapMax(0x20000ul, 0), 0x10000ul);
    CHECK_EQ_U(h5sfCapMax(0x20040ul + 4, 0) % LINE, 0);
    /* design 4.5: cap + 2 packets < fifoSize - 32 for packets up to a quarter of the ring less
     * 32 bytes, at the largest cap; aliased, cap + a packet up to half the window fits it */
    {
        unsigned long f;
        for (f = 2 * H5SF_WINDOW; f <= 0x400000ul; f += 0x1000ul) {
            unsigned long m = h5sfCapMax(f, 0), pk = f / 4 - 32;
            if (!(m + 2 * pk < f - 32)) { CHECK(0, "cap + 2 packets passes the ring"); break; }
            m = h5sfCapMax(f, H5SF_WINDOW);
            if (!(m + H5SF_WINDOW / 2 <= H5SF_WINDOW)) { CHECK(0, "cap + a packet passes the window"); break; }
        }
    }
    CHECK_EQ_U(h5sfViews(0xff000ul, H5SF_WINDOW), 17);        /* 16 cover the ring, 1 guard */
    CHECK_EQ_U(h5sfViews(0x100000ul, H5SF_WINDOW), 17);
    CHECK_EQ_U(h5sfViews(0x100004ul, H5SF_WINDOW), 18);
    CHECK_EQ_U(h5sfViews(0x20000ul, H5SF_WINDOW), 3);
    CHECK_EQ_U(H5SF_WINDOW, 0x10000ul);                       /* XP's allocation granularity */
}

/* ---- (d) the alias window ----------------------------------------------------------------- */

TEST(alias_window)
{
    CHECK(!h5sfAliasDrain(60000, 5536, 0), "plain: never");
    CHECK(!h5sfAliasDrain(60000, 5536, H5SF_WINDOW), "backlog + packet == window fits");
    CHECK(h5sfAliasDrain(60000, 5540, H5SF_WINDOW), "one dword more overlaps the bytes not yet copied");
    CHECK(h5sfAliasDrain(0, H5SF_WINDOW + 4, H5SF_WINDOW), "a packet over the window, even with no backlog");
    CHECK(!h5sfAliasTooBig(H5SF_WINDOW, H5SF_WINDOW), "a packet of exactly the window fits after a drain");
    CHECK(h5sfAliasTooBig(H5SF_WINDOW + 4, H5SF_WINDOW), "a larger one turns the shadow off");
    CHECK(!h5sfAliasTooBig(0x7fffffff, 0), "plain: never too big");
}

/* ---- (e) the log line --------------------------------------------------------------------- */

static h5sf_state state_sample(void)
{
    h5sf_state s;
    memset(&s, 0, sizeof(s));
    s.opens = 3;
    s.refused = H5SF_R_NONE;
    s.disarm = H5SF_X_NONE;
    s.views = 17;
    s.cap = 16384; s.slice = 896; s.fenceLimit = 65536;
    s.bytes[H5SF_D_CAP] = 1000; s.drains[H5SF_D_CAP] = 2;
    s.bytes[H5SF_D_ALIAS] = 24; s.drains[H5SF_D_ALIAS] = 1;
    s.bytes[H5SF_D_SWAP] = 5000000000ull; s.drains[H5SF_D_SWAP] = 70;
    s.bytes[H5SF_D_ROOM] = 64; s.drains[H5SF_D_ROOM] = 1;
    s.drains[H5SF_D_STATUS] = 9;                             /* a fence with no bytes still counts */
    s.maxBacklog = 30648; s.maxPacket = 8184; s.fences = 77; s.wraps = 5;
    s.discards = 1; s.discardBytes = 12; s.recycles = 0;
    return s;
}

TEST(log_line_exact)
{
    static const char want[] =
        "h5shadow v1 pid=4242 at=close open=3 mode=2 armed=1 refused=- disarm=- alias=1 views=17"
        " cap=16384 slice=896 fence=65536 badknob=0 bytes_sites=5000000064 bytes_forced=1024"
        " d_cap=2/1000 d_alias=1/24 d_room=1/64 d_swap=70/5000000000 d_status=9/0"
        " maxbacklog=30648 maxpacket=8184 fences=77 wraps=5 discards=1 discard_bytes=12 recycles=0\r\n";
    h5sf_cfg c = cfg_of("2", NULL, NULL, NULL);
    h5sf_state s = state_sample();
    char buf[1024];
    unsigned n = h5sfFormat(buf, sizeof(buf), &s, &c, "close", 4242);
    CHECK(strcmp(buf, want) == 0, "the log line, byte for byte");
    if (strcmp(buf, want) != 0) fprintf(stderr, "    got:  %s    want: %s", buf, want);
    CHECK_EQ_U(n, strlen(want));
}

TEST(log_line_refused_and_names)
{
    h5sf_cfg c = cfg_of("1", "0x40", "junk", "0");
    h5sf_state s;
    char buf[512];
    memset(&s, 0, sizeof(s));
    s.opens = 1; s.refused = H5SF_R_TRICKLE;
    h5sfFormat(buf, sizeof(buf), &s, &c, "open", 7);
    CHECK(strstr(buf, " mode=1 armed=0 refused=trickle-is-p2 disarm=- alias=0 views=0 cap=16384 slice=64"
                      " fence=0 badknob=1 bytes_sites=0 bytes_forced=0 maxbacklog=0") != NULL,
          "a refused open: armed=0, its reason, the knobs as parsed, no d_ fields");
    c = cfg_of("x", NULL, NULL, NULL);
    s.refused = H5SF_R_BADVALUE;
    h5sfFormat(buf, sizeof(buf), &s, &c, "open", 7);
    CHECK(strstr(buf, " mode=bad armed=0 refused=badvalue ") != NULL, "mode=bad");
    s.refused = 99; s.disarm = 99;
    h5sfFormat(buf, sizeof(buf), &s, &c, NULL, 7);
    CHECK(strstr(buf, " at=- ") && strstr(buf, " refused=- disarm=- "), "out-of-range codes print '-'");
    /* names by index: the gate's judge reads them */
    CHECK(!strcmp(h5sfDrainName[H5SF_D_CAP], "cap") && !strcmp(h5sfDrainName[H5SF_D_ALIAS], "alias") &&
          !strcmp(h5sfDrainName[H5SF_D_PACKET], "packet") && !strcmp(h5sfDrainName[H5SF_D_LOCKWT], "lockwt") &&
          !strcmp(h5sfDrainName[H5SF_D_ROOM], "room") && !strcmp(h5sfDrainName[H5SF_D_WRAP], "wrap") &&
          !strcmp(h5sfDrainName[H5SF_D_SWAP], "swap") && !strcmp(h5sfDrainName[H5SF_D_PENDING], "pending") &&
          !strcmp(h5sfDrainName[H5SF_D_HWPTR], "hwptr") && !strcmp(h5sfDrainName[H5SF_D_STATUS], "status") &&
          !strcmp(h5sfDrainName[H5SF_D_BUSY], "busy") && !strcmp(h5sfDrainName[H5SF_D_FLUSH], "flush") &&
          !strcmp(h5sfDrainName[H5SF_D_LOCK], "lock") && !strcmp(h5sfDrainName[H5SF_D_UNLOCK], "unlock") &&
          !strcmp(h5sfDrainName[H5SF_D_GET], "get") && !strcmp(h5sfDrainName[H5SF_D_GAMMA], "gamma") &&
          !strcmp(h5sfDrainName[H5SF_D_STATE], "state") && !strcmp(h5sfDrainName[H5SF_D_CLOSE], "close") &&
          !strcmp(h5sfDrainName[H5SF_D_DISARM], "disarm") && H5SF_D_N == 19,
          "drain names by index");
    CHECK(!strcmp(h5sfRefuseName[H5SF_R_AA], "aa") && !strcmp(h5sfRefuseName[H5SF_R_AAF], "aaf") &&
          !strcmp(h5sfRefuseName[H5SF_R_WINDOWED], "windowed") && !strcmp(h5sfRefuseName[H5SF_R_ASM], "asm-build") &&
          !strcmp(h5sfRefuseName[H5SF_R_FENCE], "fence-taken") && !strcmp(h5sfRefuseName[H5SF_R_PLAIN], "plain-alloc") &&
          H5SF_R_N == 16, "refusal names by index");
    CHECK(!strcmp(h5sfDisarmName[H5SF_X_PACKET], "packet-over-window") &&
          !strcmp(h5sfDisarmName[H5SF_X_TRANSPORT], "transport") && H5SF_X_N == 4, "disarm names by index");
}

TEST(log_line_truncates_safely)
{
    h5sf_cfg c = cfg_of("2", NULL, NULL, NULL);
    h5sf_state s = state_sample();
    char buf[64];
    unsigned n, sz;
    memset(buf, 'Z', sizeof(buf));
    n = h5sfFormat(buf, 1, &s, &c, "close", 1);
    CHECK(n == 0 && buf[0] == 0 && buf[1] == 'Z', "size 1: an empty string, nothing past it");
    memset(buf, 'Z', sizeof(buf));
    CHECK(h5sfFormat(buf, 0, &s, &c, "close", 1) == 0 && buf[0] == 'Z', "size 0 writes nothing");
    for (sz = 2; sz < sizeof(buf); sz++) {
        memset(buf, 'Z', sizeof(buf));
        n = h5sfFormat(buf, sz, &s, &c, "close", 1);
        if (n != sz - 1 || buf[n] != 0 || (sz < sizeof(buf) && buf[sz] != 'Z')) {
            CHECK(0, "a short buffer is filled to size - 1, NUL-terminated, never past it");
            break;
        }
    }
}

MUNIT_MAIN("h5 Glide shadow FIFO policy (h5shadow.h)",
    RUN(parse_numbers);
    RUN(switch_values);
    RUN(knob_defaults_and_rounding);
    RUN(bad_knobs_keep_defaults_and_say_so);
    RUN(refusals_alone);
    RUN(refusal_order_is_first_match);
    RUN(cap_end_rules);
    RUN(cap_max_and_views);
    RUN(alias_window);
    RUN(log_line_exact);
    RUN(log_line_refused_and_names);
    RUN(log_line_truncates_safely);
)
#endif
