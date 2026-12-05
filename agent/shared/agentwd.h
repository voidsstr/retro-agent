/* agent/shared/agentwd.h - the decision half of agent/tools/agentwd.c, the
 * native agent watchdog (2026-12-05).
 *
 * WHY A NATIVE PROGRAM. The watchdog was a batch loop (agentwd.cmd) that, every
 * 90 s, started six processes - ping, tasklist (which wakes WMI), find,
 * netstat, find, findstr. On .124's single-core Athlon XP a CPU-bound program
 * lost 15-23 ms slices for 2-5 s at every tick: measured with hitchprobe, 47
 * gaps (17 over 10 ms, max 22.8 ms) in 200 s with the loop running, 1 gap of
 * 4.8 ms with it stopped. In a game that is a few seconds of stutter every
 * 90 s - the "Unreal Tournament stutters once in a while" report. The native
 * watchdog asks the same two questions with in-process calls (a Toolhelp
 * snapshot and the TCP table), starts nothing to look, and runs at IDLE
 * priority.
 *
 * THE RULES ARE THE BATCH LOOP'S, unchanged (see the history in
 * scripts/fleet/install-agent-watchdog.py): sleep BEFORE the first look; a look
 * is ok, gone (a real process listing without the agent), notlistening (the
 * agent is listed, a real TCP table has listeners, none on 9898) or unknown (a
 * question got no usable answer - never acted on); a bad look is re-taken 20 s
 * later; only notlistening on BOTH looks kills, and gone on the second look
 * only starts one. Win32-free so tests/native/test_agentwd.c compiles exactly
 * this. */
#ifndef AGENTWD_H
#define AGENTWD_H

/* What the process listing said about the agent. */
enum wd_proc {
    WD_PROC_FOUND = 0,      /* a process with the agent's image name exists */
    WD_PROC_ABSENT,         /* a usable listing did not contain it */
    WD_PROC_UNKNOWN         /* no usable listing */
};

/* What the TCP table said about the agent's port. */
enum wd_listen {
    WD_LISTEN_YES = 0,      /* a LISTEN row on the agent's port */
    WD_LISTEN_NO,           /* a usable table with listeners, none on the port */
    WD_LISTEN_UNKNOWN       /* no usable table (an API failure, or no LISTEN row at all) */
};

/* One look's verdict - the batch loop's WD_STATE values. */
enum wd_state {
    WD_OK = 0,
    WD_GONE,
    WD_NOTLISTENING,
    WD_UNKNOWN
};

/* What to do after two looks. */
enum wd_action {
    WD_ACT_NONE = 0,        /* first look ok - no second look was taken */
    WD_ACT_FALSE_ALARM,     /* second look ok - left alone, logged */
    WD_ACT_UNKNOWN,         /* second look unusable - left alone, logged */
    WD_ACT_START,           /* second look gone - start one (nothing to kill) */
    WD_ACT_KILL_START,      /* notlistening on BOTH looks - kill, wait, start */
    WD_ACT_UNSETTLED        /* two different bad verdicts - left alone, logged */
};

/* A look's verdict. The listing is asked first: with no usable listing the
 * look is unknown whatever the port says, and an absent agent is gone whatever
 * the port says (the port may be held by something else, or by a closing
 * socket). Only a FOUND agent is judged by its port. */
static enum wd_state wd_look_verdict(enum wd_proc p, enum wd_listen l)
{
    if (p == WD_PROC_UNKNOWN)
        return WD_UNKNOWN;
    if (p == WD_PROC_ABSENT)
        return WD_GONE;
    if (l == WD_LISTEN_UNKNOWN)
        return WD_UNKNOWN;
    return l == WD_LISTEN_YES ? WD_OK : WD_NOTLISTENING;
}

/* What two looks taken `recheck` seconds apart decide. `second` is ignored when
 * `first` is WD_OK (no second look is taken). */
static enum wd_action wd_decide(enum wd_state first, enum wd_state second)
{
    if (first == WD_OK)
        return WD_ACT_NONE;
    if (second == WD_OK)
        return WD_ACT_FALSE_ALARM;
    if (second == WD_UNKNOWN)
        return WD_ACT_UNKNOWN;
    if (second == WD_GONE)
        return WD_ACT_START;
    /* second == WD_NOTLISTENING */
    return first == WD_NOTLISTENING ? WD_ACT_KILL_START : WD_ACT_UNSETTLED;
}

static const char *wd_state_name(enum wd_state s)
{
    switch (s) {
    case WD_OK:           return "ok";
    case WD_GONE:         return "gone";
    case WD_NOTLISTENING: return "notlistening";
    default:              return "unknown";
    }
}

/* A process listing this short is not a real one: an XP box lists System Idle,
 * System, smss, csrss, winlogon, services, lsass and more before any user
 * process. Fewer than this many entries reads as WD_PROC_UNKNOWN, never as
 * "the agent is absent". (A belt to wd_listing_result's braces: on NT a walk
 * that ended early is caught by `walk_complete` and `self_seen` first.) */
#define WD_MIN_REAL_LISTING 3

/* What a process walk says. `walk_complete` is true only when the snapshot and
 * the first entry were read AND the walk ended because there were no more
 * entries (Process32Next failing with ERROR_NO_MORE_FILES) - a walk that
 * stopped for any other reason may have stopped before the agent's entry, and
 * that is not evidence it is gone. `self_seen`: the walk listed the watchdog's
 * OWN process, which every real listing does - one that missed the process
 * asking is not a listing of this machine. An agent SEEN is found whatever
 * happened after it. */
static enum wd_proc wd_listing_result(int walk_complete, int self_seen, unsigned long listed, int found)
{
    if (found)
        return WD_PROC_FOUND;
    if (!walk_complete || !self_seen || listed < WD_MIN_REAL_LISTING)
        return WD_PROC_UNKNOWN;
    return WD_PROC_ABSENT;
}

/* What the TCP table says. A failed call, or a table with no listener at all
 * (every XP box listens on 135/139/445), is no answer - never "not listening". */
static enum wd_listen wd_table_result(int api_ok, int any_listen, int ours)
{
    if (!api_ok || !any_listen)
        return WD_LISTEN_UNKNOWN;
    return ours ? WD_LISTEN_YES : WD_LISTEN_NO;
}

/* A millisecond argument: decimal digits only, non-empty, at most one day.
 * "20s", "-5", " 5", "" and an overflowing number are refused, not read as 0 -
 * a 0 or a 20 (ms, meant as s) recheck is exactly the boot-time kill. */
#define WD_MAX_MS 86400000UL
static int wd_parse_ms(const char *s, unsigned long *out)
{
    unsigned long v = 0;
    if (!s || !*s)
        return 0;
    for (; *s; s++) {
        if (*s < '0' || *s > '9')
            return 0;
        v = v * 10 + (unsigned long)(*s - '0');
        if (v > WD_MAX_MS)
            return 0;
    }
    *out = v;
    return 1;
}

/* The floors an ARMED watchdog's timings must meet (the Run key passes none,
 * so the defaults - 90 s first look and period, 20 s recheck, 60 s gone-wait -
 * are what runs; these only stop a hand-written command line from recreating
 * the 2026-12-04 kills). The agent listens ~16 s after it starts, so a first
 * look under 30 s can catch a healthy agent before it listens; the recheck is
 * the batch loop's 20 s. -sim has no floors: it acts on nothing. */
#define WD_ARMED_MIN_FIRSTLOOK_MS 30000UL
#define WD_ARMED_MIN_PERIOD_MS    30000UL
#define WD_ARMED_MIN_RECHECK_MS   20000UL
#define WD_ARMED_MIN_GONEWAIT_MS  10000UL
#define WD_MIN_GONEPOLL_MS          500UL
static const char *wd_armed_timing_refusal(unsigned long firstlook, unsigned long period,
                                           unsigned long recheck, unsigned long gonewait,
                                           unsigned long gonepoll)
{
    if (firstlook < WD_ARMED_MIN_FIRSTLOOK_MS) return "first look under 30 s";
    if (period < WD_ARMED_MIN_PERIOD_MS)       return "period under 30 s";
    if (recheck < WD_ARMED_MIN_RECHECK_MS)     return "recheck under 20 s";
    if (gonewait < WD_ARMED_MIN_GONEWAIT_MS)   return "gone-wait under 10 s";
    if (gonepoll < WD_MIN_GONEPOLL_MS)         return "gone-poll under 0.5 s";
    return 0;
}

/* Case-insensitive ASCII compare of a listing's image name with the agent's.
 * Win9x's Toolhelp reports a FULL path, NT the bare name, so only the part
 * after the last '\\' or '/' is compared. */
static int wd_image_matches(const char *listed, const char *image)
{
    const char *b = listed, *p;
    for (p = listed; *p; p++)
        if (*p == '\\' || *p == '/')
            b = p + 1;
    for (; *b && *image; b++, image++) {
        char x = *b, y = *image;
        if (x >= 'A' && x <= 'Z') x = (char)(x - 'A' + 'a');
        if (y >= 'A' && y <= 'Z') y = (char)(y - 'A' + 'a');
        if (x != y)
            return 0;
    }
    return *b == '\0' && *image == '\0';
}

/* The TCP table stores a port in network byte order in the low 16 bits of a
 * DWORD (MIB_TCPROW.dwLocalPort). Swapped here rather than through ntohs so
 * the watchdog needs no Winsock import. */
static unsigned short wd_row_port(unsigned long dwLocalPort)
{
    return (unsigned short)(((dwLocalPort & 0xFFu) << 8) | ((dwLocalPort >> 8) & 0xFFu));
}

#endif /* AGENTWD_H */
