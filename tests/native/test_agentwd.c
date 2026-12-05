/* agent/shared/agentwd.h - the native agent watchdog's decisions (2026-12-05).
 *
 * The watchdog decides whether to KILL the agent on a fleet box that may need a
 * person at the keyboard to recover, so what is pinned here is mostly what it
 * must NOT do: act on one bad look, act on an unusable answer, read an early
 * end of a process walk or an empty TCP table as evidence, or kill an agent
 * that is merely absent. The rules are the batch loop's (agentwd.cmd, verified
 * on .124 with install-agent-watchdog.py --simulate, 9/9 cases), unchanged;
 * only the way a look is taken moved in-process (agent/tools/agentwd.c), and
 * agentwd.c classifies every Win32 answer through the functions tested here. */
#include <stdio.h>
#include <string.h>
#include "../../agent/shared/agentwd.h"

static int fails = 0, runs = 0;
#define CHECK(c, msg) do { runs++; if (!(c)) { fails++; printf("  [FAIL] %s\n", msg); } else printf("  [ ok ] %s\n", msg); } while (0)

static const enum wd_state ALL[] = { WD_OK, WD_GONE, WD_NOTLISTENING, WD_UNKNOWN };

/* network-order low word of MIB_TCPROW.dwLocalPort, as a little-endian DWORD reads it */
static unsigned long as_row(unsigned short port)
{
    return (unsigned long)(((port & 0xFFu) << 8) | ((port >> 8) & 0xFFu));
}

static void verdicts(void)
{
    /* every (listing, table) pair - the whole table, so no pair can drift */
    static const struct { enum wd_proc p; enum wd_listen l; enum wd_state want; const char *why; } T[] = {
        { WD_PROC_FOUND,   WD_LISTEN_YES,     WD_OK,           "listed and listening = ok" },
        { WD_PROC_FOUND,   WD_LISTEN_NO,      WD_NOTLISTENING, "listed, real table, nothing on the port = notlistening" },
        { WD_PROC_FOUND,   WD_LISTEN_UNKNOWN, WD_UNKNOWN,      "listed, no usable table = unknown, never notlistening" },
        { WD_PROC_ABSENT,  WD_LISTEN_YES,     WD_GONE,         "absent from a real listing = gone, even if the port is held" },
        { WD_PROC_ABSENT,  WD_LISTEN_NO,      WD_GONE,         "absent + nothing on the port = gone, never notlistening" },
        { WD_PROC_ABSENT,  WD_LISTEN_UNKNOWN, WD_GONE,         "absent + no table = gone" },
        { WD_PROC_UNKNOWN, WD_LISTEN_YES,     WD_UNKNOWN,      "no usable listing = unknown, whatever the port says" },
        { WD_PROC_UNKNOWN, WD_LISTEN_NO,      WD_UNKNOWN,      "no usable listing + nothing on the port = unknown (the old 'no line = gone' bug)" },
        { WD_PROC_UNKNOWN, WD_LISTEN_UNKNOWN, WD_UNKNOWN,      "nothing usable at all = unknown" },
    };
    size_t i;
    for (i = 0; i < sizeof(T) / sizeof(T[0]); i++)
        CHECK(wd_look_verdict(T[i].p, T[i].l) == T[i].want, T[i].why);
}

static void decisions(void)
{
    size_t i, j;
    int kills = 0, starts = 0;

    /* first look ok: no second look, nothing to do - whatever `second` holds */
    for (j = 0; j < 4; j++)
        CHECK(wd_decide(WD_OK, ALL[j]) == WD_ACT_NONE, "a first look of ok never acts");

    for (i = 1; i < 4; i++) {
        CHECK(wd_decide(ALL[i], WD_OK) == WD_ACT_FALSE_ALARM, "second look ok = false alarm, left alone");
        CHECK(wd_decide(ALL[i], WD_UNKNOWN) == WD_ACT_UNKNOWN, "second look unusable = left alone");
        CHECK(wd_decide(ALL[i], WD_GONE) == WD_ACT_START, "second look gone = start one, kill nothing");
    }
    CHECK(wd_decide(WD_NOTLISTENING, WD_NOTLISTENING) == WD_ACT_KILL_START,
          "notlistening on BOTH looks is the only kill");
    CHECK(wd_decide(WD_GONE, WD_NOTLISTENING) == WD_ACT_UNSETTLED,
          "gone then notlistening = two different verdicts, left alone");
    CHECK(wd_decide(WD_UNKNOWN, WD_NOTLISTENING) == WD_ACT_UNSETTLED,
          "unknown then notlistening = left alone (an unusable look is not half of a kill)");

    /* the whole table: exactly ONE pair kills, and only pairs whose second look
     * is gone start without a kill */
    for (i = 0; i < 4; i++)
        for (j = 0; j < 4; j++) {
            enum wd_action a = wd_decide(ALL[i], ALL[j]);
            kills += a == WD_ACT_KILL_START;
            starts += a == WD_ACT_START;
        }
    CHECK(kills == 1, "exactly one of the 16 look pairs kills");
    CHECK(starts == 3, "exactly the three bad-then-gone pairs start one");
    /* the 2026-12-04 bug: one look's 'not found' killed a healthy agent at boot */
    for (j = 0; j < 4; j++)
        CHECK(wd_decide(WD_GONE, ALL[j]) != WD_ACT_KILL_START, "a gone first look never leads to a kill");
    for (i = 0; i < 4; i++)
        CHECK(wd_decide(ALL[i], WD_UNKNOWN) != WD_ACT_KILL_START && wd_decide(ALL[i], WD_UNKNOWN) != WD_ACT_START,
              "an unusable second look never acts");
}

static void listing_and_table(void)
{
    /* the process walk: (walk_complete, self_seen, listed, found) */
    CHECK(wd_listing_result(1, 1, 24, 1) == WD_PROC_FOUND, "a complete walk that saw the agent = found");
    CHECK(wd_listing_result(0, 0, 5, 1) == WD_PROC_FOUND, "an agent SEEN is found even if the walk then failed");
    CHECK(wd_listing_result(1, 0, 24, 1) == WD_PROC_FOUND, "an agent SEEN is found even if the walk missed us");
    CHECK(wd_listing_result(1, 1, 24, 0) == WD_PROC_ABSENT, "a complete, real walk without the agent = absent");
    CHECK(wd_listing_result(0, 1, 24, 0) == WD_PROC_UNKNOWN,
          "a walk that ENDED EARLY is no evidence of absence (it may have stopped before the agent)");
    CHECK(wd_listing_result(1, 0, 24, 0) == WD_PROC_UNKNOWN,
          "a 'complete' walk that never listed the watchdog itself is not a listing of this machine");
    CHECK(wd_listing_result(0, 0, 0, 0) == WD_PROC_UNKNOWN, "no snapshot at all = unknown");
    CHECK(wd_listing_result(1, 1, WD_MIN_REAL_LISTING - 1, 0) == WD_PROC_UNKNOWN,
          "a listing too short to be real = unknown");
    CHECK(wd_listing_result(1, 1, WD_MIN_REAL_LISTING, 0) == WD_PROC_ABSENT, "the floor itself is a real listing");
    {
        /* only ONE combination of the three guards reads as absent */
        int c, sf, absent = 0;
        unsigned long n;
        for (c = 0; c <= 1; c++)
            for (sf = 0; sf <= 1; sf++)
                for (n = 0; n <= 30; n++)
                    if (wd_listing_result(c, sf, n, 0) == WD_PROC_ABSENT) {
                        absent++;
                        CHECK(c && sf && n >= WD_MIN_REAL_LISTING, "absent only from a complete, real walk that saw us");
                    }
        CHECK(absent == 31 - WD_MIN_REAL_LISTING, "every complete, real walk without the agent is absent");
    }
    /* the TCP table */
    CHECK(wd_table_result(1, 1, 1) == WD_LISTEN_YES, "a real table with our port = listening");
    CHECK(wd_table_result(1, 1, 0) == WD_LISTEN_NO, "a real table without our port = not listening");
    CHECK(wd_table_result(0, 1, 0) == WD_LISTEN_UNKNOWN, "a failed call is no answer, never 'not listening'");
    CHECK(wd_table_result(0, 0, 0) == WD_LISTEN_UNKNOWN, "a failed call with nothing read = unknown");
    CHECK(wd_table_result(1, 0, 0) == WD_LISTEN_UNKNOWN, "a table with NO listener at all is no answer");
    CHECK(wd_table_result(0, 1, 1) == WD_LISTEN_UNKNOWN, "a failed call is unknown even if a row matched");
}

static void names_and_ports(void)
{
    static const unsigned short others[] = { 80, 135, 139, 445, 1026, 9896, 9897, 9899 };
    size_t i;
    CHECK(wd_image_matches("retro_agent.exe", "retro_agent.exe"), "NT bare name matches");
    CHECK(wd_image_matches("RETRO_AGENT.EXE", "retro_agent.exe"), "case-insensitive (Windows names)");
    CHECK(wd_image_matches("C:\\RETRO_AGENT\\RETRO_AGENT.EXE", "retro_agent.exe"),
          "Win9x full path matches on its last component");
    CHECK(wd_image_matches("C:/RETRO_AGENT/retro_agent.exe", "retro_agent.exe"), "a '/' path matches too");
    CHECK(!wd_image_matches("retro_agent.exe.old", "retro_agent.exe"), "a longer name is not the agent");
    CHECK(!wd_image_matches("old_retro_agent.exe", "retro_agent.exe"), "a prefixed name is not the agent");
    CHECK(!wd_image_matches("retro_agen", "retro_agent.exe"), "a truncated name is not the agent");
    CHECK(!wd_image_matches("agentwd.exe", "retro_agent.exe"), "the watchdog is not the agent");
    CHECK(!wd_image_matches("C:\\RETRO_AGENT\\agentwd.exe", "retro_agent.exe"), "the watchdog by path is not the agent");
    /* 9898 = 0x26AA; the table stores it network-order in the low word, which a
     * little-endian DWORD reads as 0xAA26 */
    CHECK(wd_row_port(0xAA26u) == 9898, "9898 from MIB_TCPROW.dwLocalPort (network order)");
    CHECK(wd_row_port(0xFFFFAA26u) == 9898, "only the low 16 bits are the port");
    CHECK(wd_row_port(0x26AAu) != 9898, "a host-order read would miss the agent's port");
    CHECK(wd_row_port(0xA926u) == 9897,
          "9897 - the alt listener that stays bound when the main loop dies - reads as 9897, never 9898");
    for (i = 0; i < sizeof(others) / sizeof(others[0]); i++) {
        CHECK(wd_row_port(as_row(others[i])) == others[i], "every port round-trips");
        CHECK(wd_row_port(as_row(others[i])) != 9898, "no other port aliases onto 9898");
    }
    CHECK(strcmp(wd_state_name(WD_NOTLISTENING), "notlistening") == 0 &&
          strcmp(wd_state_name(WD_GONE), "gone") == 0 && strcmp(wd_state_name(WD_OK), "ok") == 0 &&
          strcmp(wd_state_name(WD_UNKNOWN), "unknown") == 0,
          "state names are the batch loop's WD_STATE words (the log and --simulate read them)");
}

static void arguments(void)
{
    unsigned long v = 12345;
    CHECK(wd_parse_ms("90000", &v) && v == 90000, "a plain millisecond count parses");
    CHECK(wd_parse_ms("0", &v) && v == 0, "0 parses (the floors, not the parser, refuse it armed)");
    v = 7;
    CHECK(!wd_parse_ms("", &v) && v == 7, "an empty number is refused and leaves the value alone");
    CHECK(!wd_parse_ms("20s", &v), "a unit suffix is refused, not read as 20 ms");
    CHECK(!wd_parse_ms("-5", &v), "a negative number is refused, not wrapped to 4 billion");
    CHECK(!wd_parse_ms(" 5", &v), "leading space is refused");
    CHECK(!wd_parse_ms("99999999999", &v), "an overflowing number is refused");
    CHECK(!wd_parse_ms("86400001", &v) && wd_parse_ms("86400000", &v), "at most one day");
    CHECK(!wd_parse_ms(NULL, &v), "a missing value is refused");

    CHECK(wd_armed_timing_refusal(90000, 90000, 20000, 60000, 2000) == 0, "the defaults are allowed armed");
    CHECK(wd_armed_timing_refusal(30000, 30000, 20000, 30000, 1000) == 0, "the live-test timings are allowed armed");
    CHECK(wd_armed_timing_refusal(0, 90000, 20000, 60000, 2000) != 0,
          "an armed first look of 0 is refused (the 11:02 boot kill)");
    CHECK(wd_armed_timing_refusal(90000, 90000, 20, 60000, 2000) != 0,
          "an armed recheck of 20 (ms, meant as s) is refused");
    CHECK(wd_armed_timing_refusal(90000, 1000, 20000, 60000, 2000) != 0, "an armed 1 s period is refused");
    CHECK(wd_armed_timing_refusal(90000, 90000, 20000, 0, 2000) != 0, "an armed gone-wait of 0 is refused");
    CHECK(wd_armed_timing_refusal(90000, 90000, 20000, 60000, 0) != 0, "a gone-poll of 0 (a busy loop) is refused");
}

int main(void)
{
    printf("test_agentwd (agent/shared/agentwd.h)\n");
    verdicts();
    decisions();
    listing_and_table();
    names_and_ports();
    arguments();
    printf("  %d/%d passed\n", runs - fails, runs);
    return fails ? 1 : 0;
}
