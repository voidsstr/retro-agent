/*
 * agentwd.exe - the retro agent's watchdog, as a native program (2026-12-05).
 *
 * It restarts the agent when its process is gone or no longer LISTENS on
 * 9898 - the same rules as the batch loop it replaces (agentwd.cmd,
 * scripts/fleet/install-agent-watchdog.py), decided by agent/shared/agentwd.h.
 * Like the loop, it cannot see an agent that is hung with its socket still
 * listening: the kernel keeps accepting into the backlog, so only a protocol
 * PING could tell, and that is deliberately not attempted here.
 *
 * Why it is a program now: the batch loop started six processes every 90 s
 * (ping, tasklist - which wakes WMI - find, netstat, find, findstr). On .124's
 * single-core Athlon XP a CPU-bound program lost 15-23 ms slices for 2-5 s at
 * every tick (hitchprobe: 47 gaps, max 22.8 ms, in 200 s with the loop running;
 * 1 gap of 4.8 ms without it) - a few seconds of stutter in every game, every
 * 90 s. This program asks the same questions in-process: a Toolhelp process
 * snapshot and the TCP table (iphlpapi, loaded at run time). It starts nothing
 * to look and never shows a window.
 *
 * It runs at IDLE priority, which does NOT mean a game never yields to it:
 * while a CPU-bound game runs, XP's balance-set manager lifts a thread that has
 * been ready for ~4 s to priority 15 for a quantum, so a look runs ~4 s late and
 * above the game for the few milliseconds it takes. That is what hitchprobe
 * measures (voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/hitch/); every bad
 * verdict also logs how long its looks took. The agent it starts gets NORMAL
 * priority explicitly (a child of an IDLE-class process would inherit IDLE).
 *
 * NT ONLY. On Windows 9x a console program's console is a DOS VM parented to
 * it; TerminateProcess orphans that VM, and Windows then will not shut down
 * past it (CLAUDE.md, agent 1.85.4). On 9x this program logs that and exits.
 *
 *   agentwd.exe          the watchdog - the Run key starts it with NO arguments:
 *                        first look after 90 s, then every 90 s; a bad look is
 *                        re-taken 20 s later; a killed agent gets 60 s to go
 *   agentwd.exe -log <file> -agent <exe> -firstlook|-period|-recheck|-gonewait|
 *               -gonepoll <ms>
 *                        armed, for a live test; every timing must meet its
 *                        floor in agentwd.h (wd_armed_timing_refusal)
 *   agentwd.exe -sim -log <file> -look1 <image>:<port>[:<knob>] -look2 ...
 *               -period <ms> -recheck <ms> -gonewait <ms> -iterations 1
 *                        one disarmed cycle, for --simulate: the kill and the
 *                        start are log lines only, and no mutex is taken. A
 *                        knob makes one Win32 answer fail AT THE API BOUNDARY,
 *                        so the box runs the real branch that reads it:
 *                        failsnap (no snapshot), failwalk (the walk ends early
 *                        with an error), failtcp (GetTcpTable fails), emptytable
 *                        (the table has no rows)
 *
 * Exit codes - the watchdog itself never exits:
 *   0  -iterations ran out (-sim)
 *   2  REFUSED: a bad argument, or an armed run asking for a look override,
 *      -iterations, or a timing under its floor ("REFUSED: ..." in the log)
 *   3  Windows 9x (logged)
 *   4  another armed watchdog already runs (logged)
 *
 * Build (the installer does this; flags fixed so the result is reproducible):
 *   i686-w64-mingw32-gcc -O2 -s -mwindows -march=i586 -Wall -Wextra -Werror
 *       -fno-stack-protector -Wl,--no-insert-timestamp -o agentwd.exe agentwd.c
 */
#include <windows.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../shared/agentwd.h"

#define AGENTWD_VERSION "2.1"
#define MUTEX_NAME      "RetroAgentWatchdogNative"
#define RC_REFUSED      2
#define RC_WIN9X        3
#define RC_RUNNING      4
#define FIRSTLOOK_ONE_PERIOD 0xFFFFFFFFu   /* the default: the first look waits one period */

/* MIB_TCPROW / MIB_TCPTABLE, declared here so no Winsock header is needed. */
typedef struct { DWORD state, laddr, lport, raddr, rport; } wd_tcprow;
typedef struct { DWORD n; wd_tcprow row[1]; } wd_tcptable;
#define WD_TCP_STATE_LISTEN 2
typedef DWORD (WINAPI *get_tcp_table_t)(wd_tcptable *, DWORD *, BOOL);
typedef BOOL (WINAPI *set_shutdown_params_t)(DWORD, DWORD);

/* -sim knobs (look_cfg.knobs): each fails one Win32 answer where it is read */
#define K_FAILSNAP   1u
#define K_FAILWALK   2u
#define K_FAILTCP    4u
#define K_EMPTYTABLE 8u
#define K_FAILWALK_AFTER 5ul        /* failwalk: entries read before the walk "fails" */

typedef struct {
    char image[64];
    unsigned short port;
    unsigned knobs;             /* -sim only */
} look_cfg;

typedef struct {
    enum wd_state state;
    DWORD ms;                   /* how long the look took */
    char detail[512];           /* what the look saw - logged on a bad verdict */
} look_result;

static char g_log[MAX_PATH], g_agent[MAX_PATH], g_dir[MAX_PATH];
static DWORD g_period = 90000, g_recheck = 20000, g_gonewait = 60000, g_gonepoll = 2000;
static DWORD g_firstlook = FIRSTLOOK_ONE_PERIOD;
static long g_iterations = 0;            /* 0 = forever */
static int g_sim = 0;
static look_cfg g_look[2];
static get_tcp_table_t g_get_tcp_table;

static void wd_log(const char *fmt, ...)
{
    char line[1024];
    int n;
    SYSTEMTIME t;
    va_list ap;
    HANDLE h;
    DWORD w;

    GetLocalTime(&t);
    n = _snprintf(line, sizeof(line) - 3, "%04u-%02u-%02u %02u:%02u:%02u ",
                  t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
    if (n < 0) n = 0;
    va_start(ap, fmt);
    {
        int m = _vsnprintf(line + n, sizeof(line) - 3 - (size_t)n, fmt, ap);
        n = (m < 0) ? (int)(sizeof(line) - 3) : n + m;
    }
    va_end(ap);
    line[n++] = '\r';
    line[n++] = '\n';
    h = CreateFileA(g_log, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                    OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return;
    SetFilePointer(h, 0, NULL, FILE_END);
    WriteFile(h, line, (DWORD)n, &w, NULL);
    CloseHandle(h);
}

/* "90 s" for whole seconds, "500 ms" otherwise: the arguments are milliseconds,
 * the log speaks seconds, and a value must never print as a misleading 0 s. */
static const char *fmt_ms(char *buf, size_t n, DWORD ms)
{
    if (ms % 1000 == 0)
        _snprintf(buf, n, "%lu s", (unsigned long)(ms / 1000));
    else
        _snprintf(buf, n, "%lu ms", (unsigned long)ms);
    buf[n - 1] = '\0';
    return buf;
}

/* Every process whose image is `image`: count of matches, their PIDs (up to
 * `max`), and how many processes the walk saw. The verdict is
 * wd_listing_result's: a walk that did not end for lack of entries, or that
 * never listed this process itself, proves nothing about absence. */
static enum wd_proc list_agent(const char *image, unsigned knobs, DWORD *pids, int max,
                               int *nfound, unsigned long *nlisted, DWORD *err)
{
    HANDLE s;
    PROCESSENTRY32 pe;
    unsigned long listed = 0;
    DWORD self = GetCurrentProcessId();
    int found = 0, complete, self_seen = 0, cut = 0;

    *nfound = 0;
    *nlisted = 0;
    *err = 0;
    s = (knobs & K_FAILSNAP) ? INVALID_HANDLE_VALUE : CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (s == INVALID_HANDLE_VALUE) {
        *err = (knobs & K_FAILSNAP) ? ERROR_NOT_SUPPORTED : GetLastError();
        return wd_listing_result(0, 0, 0, 0);
    }
    pe.dwSize = sizeof(pe);
    if (Process32First(s, &pe)) {
        do {
            listed++;
            if (pe.th32ProcessID == self)
                self_seen = 1;
            if (wd_image_matches(pe.szExeFile, image)) {
                if (found < max)
                    pids[found] = pe.th32ProcessID;
                found++;
            }
            pe.dwSize = sizeof(pe);
            cut = (knobs & K_FAILWALK) && listed >= K_FAILWALK_AFTER;
        } while (!cut && Process32Next(s, &pe));
    }
    /* XP's Process32Next maps the snapshot section on EVERY call and returns
     * FALSE with that error when the map fails - possibly before the agent's
     * entry. Only ERROR_NO_MORE_FILES means the walk saw everything. */
    *err = cut ? ERROR_NOT_ENOUGH_MEMORY : GetLastError();
    complete = (*err == ERROR_NO_MORE_FILES);
    if (complete)
        *err = 0;
    CloseHandle(s);
    *nfound = found;
    *nlisted = listed;
    return wd_listing_result(complete, self_seen, listed, found);
}

/* Is anything LISTENING on `port`? Writes the listening ports into `ports`.
 * The verdict is wd_table_result's: a failed call or a table with no listener
 * at all is no answer, never "not listening". */
static enum wd_listen agent_listening(unsigned short port, unsigned knobs, char *ports, size_t plen,
                                      DWORD *err)
{
    wd_tcptable *t;
    DWORD size = 0, rc, i;
    int any = 0, ours = 0;
    size_t used = 0;

    ports[0] = '\0';
    *err = 0;
    if (!g_get_tcp_table) {                  /* no iphlpapi.dll */
        *err = ERROR_PROC_NOT_FOUND;
        return wd_table_result(0, 0, 0);
    }
    rc = g_get_tcp_table(NULL, &size, FALSE);
    if (rc != ERROR_INSUFFICIENT_BUFFER && rc != NO_ERROR) {
        *err = rc;
        return wd_table_result(0, 0, 0);
    }
    size += 32 * sizeof(wd_tcprow);          /* room for rows added between the calls */
    t = (wd_tcptable *)HeapAlloc(GetProcessHeap(), 0, size);
    if (!t) {
        *err = ERROR_NOT_ENOUGH_MEMORY;
        return wd_table_result(0, 0, 0);
    }
    rc = g_get_tcp_table(t, &size, FALSE);
    if (knobs & K_FAILTCP)                   /* -sim: as if this real call had failed */
        rc = ERROR_NOT_SUPPORTED;
    if (rc != NO_ERROR) {
        HeapFree(GetProcessHeap(), 0, t);
        *err = rc;
        return wd_table_result(0, 0, 0);
    }
    if (knobs & K_EMPTYTABLE)                /* -sim: as if the real table had no rows */
        t->n = 0;
    for (i = 0; i < t->n; i++) {
        unsigned short p;
        if (t->row[i].state != WD_TCP_STATE_LISTEN)
            continue;
        any = 1;
        p = wd_row_port(t->row[i].lport);
        if (p == port)
            ours = 1;
        if (used + 8 < plen) {
            int k = _snprintf(ports + used, plen - used, "%s%u", used ? " " : "", p);
            if (k > 0)
                used += (size_t)k;
        }
    }
    HeapFree(GetProcessHeap(), 0, t);
    return wd_table_result(1, any, ours);
}

static void look(const look_cfg *c, look_result *r)
{
    DWORD pids[8], perr = 0, terr = 0, t0 = GetTickCount();
    int nfound = 0;
    unsigned long nlisted = 0;
    char ports[256];
    enum wd_proc p = list_agent(c->image, c->knobs, pids, 8, &nfound, &nlisted, &perr);
    enum wd_listen l = WD_LISTEN_UNKNOWN;

    ports[0] = '\0';
    if (p == WD_PROC_FOUND)
        l = agent_listening(c->port, c->knobs, ports, sizeof(ports), &terr);
    r->state = wd_look_verdict(p, l);
    if (p == WD_PROC_UNKNOWN)
        _snprintf(r->detail, sizeof(r->detail), "  process listing: no usable answer (error %lu, %lu listed)",
                  (unsigned long)perr, nlisted);
    else if (p == WD_PROC_ABSENT)
        _snprintf(r->detail, sizeof(r->detail), "  process listing: no %s among %lu processes",
                  c->image, nlisted);
    else if (l == WD_LISTEN_UNKNOWN && terr)
        _snprintf(r->detail, sizeof(r->detail), "  %s pid %lu listed (%d); TCP table: no usable answer (error %lu)",
                  c->image, (unsigned long)pids[0], nfound, (unsigned long)terr);
    else if (l == WD_LISTEN_UNKNOWN)
        _snprintf(r->detail, sizeof(r->detail), "  %s pid %lu listed (%d); TCP table: no usable answer "
                  "(no LISTEN row at all)", c->image, (unsigned long)pids[0], nfound);
    else
        _snprintf(r->detail, sizeof(r->detail), "  %s pid %lu listed (%d); listening ports: %s",
                  c->image, (unsigned long)pids[0], nfound, ports);
    r->detail[sizeof(r->detail) - 1] = '\0';
    r->ms = GetTickCount() - t0;
}

/* Kill every process with the agent's image, then wait until a COMPLETE
 * listing no longer shows one (TerminateProcess returns before the process
 * has gone, and a copy started into that window exits on its mutex). */
static void kill_agent(const char *image)
{
    DWORD pids[16], err, t0, waited;
    int n = 0, i;
    unsigned long listed;

    if (g_sim) {
        wd_log("SIM-KILL");
    } else {
        if (list_agent(image, 0, pids, 16, &n, &listed, &err) == WD_PROC_UNKNOWN)
            wd_log("  kill: the process listing gave no usable answer (error %lu); %d listed to kill",
                   (unsigned long)err, n);
        for (i = 0; i < n && i < 16; i++) {
            HANDLE h = OpenProcess(PROCESS_TERMINATE, FALSE, pids[i]);
            if (!h) {
                wd_log("  cannot open pid %lu to kill it: error %lu", (unsigned long)pids[i],
                       (unsigned long)GetLastError());
                continue;
            }
            if (!TerminateProcess(h, 1))
                wd_log("  TerminateProcess(pid %lu) failed: error %lu", (unsigned long)pids[i],
                       (unsigned long)GetLastError());
            CloseHandle(h);
        }
    }
    t0 = GetTickCount();
    for (;;) {
        enum wd_proc p = list_agent(image, 0, pids, 16, &n, &listed, &err);
        waited = GetTickCount() - t0;
        if (p == WD_PROC_ABSENT) {
            wd_log("  gone %lu ms after the kill", (unsigned long)waited);
            return;
        }
        if (waited >= g_gonewait)
            break;
        Sleep(g_gonepoll);
    }
    wd_log("the killed agent is still listed after %lu s - starting one anyway",
           (unsigned long)(waited / 1000));
}

/* Start the agent and return at once - never wait on it: the watchdog keeps
 * looking after it acts. */
static void start_agent(void)
{
    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    char cmdline[MAX_PATH + 4];

    if (g_sim) {
        wd_log("SIM-START");
        return;
    }
    memset(&si, 0, sizeof(si));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_SHOWMINNOACTIVE;     /* never take the focus from a fullscreen game */
    _snprintf(cmdline, sizeof(cmdline), "\"%s\"", g_agent);
    cmdline[sizeof(cmdline) - 1] = '\0';
    if (!CreateProcessA(g_agent, cmdline, NULL, NULL, FALSE,
                        CREATE_NEW_CONSOLE | NORMAL_PRIORITY_CLASS, NULL, g_dir, &si, &pi)) {
        wd_log("could not start %s: error %lu", g_agent, (unsigned long)GetLastError());
        return;
    }
    wd_log("  started %s as pid %lu", g_agent, (unsigned long)pi.dwProcessId);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
}

/* "<image>:<port>[:<knob>]" - strict: a bad port or an unknown knob is
 * refused, never read as 0 or ignored. */
static int parse_look(const char *arg, look_cfg *c)
{
    const char *colon = strchr(arg, ':');
    char *end;
    unsigned long port;
    size_t n;
    if (!colon)
        return 0;
    n = (size_t)(colon - arg);
    if (n == 0 || n >= sizeof(c->image))
        return 0;
    memcpy(c->image, arg, n);
    c->image[n] = '\0';
    if (colon[1] < '0' || colon[1] > '9')
        return 0;
    port = strtoul(colon + 1, &end, 10);
    if (port == 0 || port > 65535)
        return 0;
    c->port = (unsigned short)port;
    c->knobs = 0;
    if (!strcmp(end, ":failsnap"))
        c->knobs = K_FAILSNAP;
    else if (!strcmp(end, ":failwalk"))
        c->knobs = K_FAILWALK;
    else if (!strcmp(end, ":failtcp"))
        c->knobs = K_FAILTCP;
    else if (!strcmp(end, ":emptytable"))
        c->knobs = K_EMPTYTABLE;
    else if (*end)
        return 0;
    return 1;
}

int WINAPI WinMain(HINSTANCE hi, HINSTANCE hp, LPSTR cmd, int show)
{
    int argc = __argc, i, sim_only = 0;
    char **argv = __argv;
    char *slash, why[200];
    const char *refused = NULL;
    unsigned long pid = (unsigned long)GetCurrentProcessId();
    DWORD first;
    long cycles = 0;
    HMODULE ip;
    (void)hi; (void)hp; (void)cmd; (void)show;

    GetModuleFileNameA(NULL, g_dir, sizeof(g_dir));
    slash = strrchr(g_dir, '\\');
    if (slash)
        *slash = '\0';
    _snprintf(g_log, sizeof(g_log), "%s\\agentwd.log", g_dir);
    _snprintf(g_agent, sizeof(g_agent), "%s\\retro_agent.exe", g_dir);
    g_log[sizeof(g_log) - 1] = g_agent[sizeof(g_agent) - 1] = '\0';
    strcpy(g_look[0].image, "retro_agent.exe");
    g_look[0].port = 9898;
    g_look[1] = g_look[0];

    /* Every argument is checked; the first problem is remembered and refused
     * below, once -log (which may come later) is known. */
#define REFUSE(...) do { if (!refused) { _snprintf(why, sizeof(why), __VA_ARGS__); \
                                         why[sizeof(why) - 1] = '\0'; refused = why; } } while (0)
    for (i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;
        DWORD *ms = NULL;
        unsigned long x;
        if (!strcmp(a, "-sim")) { g_sim = 1; continue; }
        if (!strcmp(a, "-period")) ms = &g_period;
        else if (!strcmp(a, "-recheck")) ms = &g_recheck;
        else if (!strcmp(a, "-gonewait")) ms = &g_gonewait;
        else if (!strcmp(a, "-gonepoll")) ms = &g_gonepoll;
        else if (!strcmp(a, "-firstlook")) ms = &g_firstlook;
        else if (strcmp(a, "-log") && strcmp(a, "-agent") && strcmp(a, "-iterations") &&
                 strcmp(a, "-look1") && strcmp(a, "-look2")) {
            REFUSE("unknown argument %.40s", a);
            continue;
        }
        if (!v) {
            REFUSE("%s needs a value", a);
            break;
        }
        i++;
        if (ms) {
            if (wd_parse_ms(v, &x))
                *ms = (DWORD)x;
            else
                REFUSE("%s %.40s is not a millisecond count", a, v);
        } else if (!strcmp(a, "-log")) {
            lstrcpynA(g_log, v, sizeof(g_log));
        } else if (!strcmp(a, "-agent")) {
            lstrcpynA(g_agent, v, sizeof(g_agent));
        } else if (!strcmp(a, "-iterations")) {
            sim_only = 1;
            if (wd_parse_ms(v, &x) && x > 0)
                g_iterations = (long)x;
            else
                REFUSE("-iterations %.40s is not a positive count", v);
        } else {                             /* -look1 / -look2 */
            sim_only = 1;
            if (!parse_look(v, &g_look[a[5] - '1']))
                REFUSE("%s %.60s is not <image>:<port>[:failsnap|:failwalk|:failtcp|:emptytable]", a, v);
        }
    }
    first = g_firstlook == FIRSTLOOK_ONE_PERIOD ? g_period : g_firstlook;
    /* An ARMED watchdog looks only at the agent, and only on timings that
     * cannot recreate the 2026-12-04 kills: a look override pointed at another
     * image or port would kill a healthy agent, -iterations would end
     * supervision, and a first look or recheck in milliseconds (meant as
     * seconds) is the boot-time kill. */
    if (!g_sim) {
        const char *t = wd_armed_timing_refusal(first, g_period, g_recheck, g_gonewait, g_gonepoll);
        if (sim_only)
            REFUSE("an armed watchdog may not override a look or set -iterations (-sim only)");
        else if (t)
            REFUSE("an armed watchdog may not run with a %s", t);
    }
    if (refused) {
        wd_log("REFUSED: %s - agentwd %s (pid %lu) exits without looking", refused, AGENTWD_VERSION, pid);
        return RC_REFUSED;
    }
#undef REFUSE
    if (GetVersion() & 0x80000000UL) {
        wd_log("agentwd %s (pid %lu): Windows 9x is not supported - killing a 9x console program "
               "orphans its DOS VM and Windows will not shut down past it; exiting", AGENTWD_VERSION, pid);
        return RC_WIN9X;
    }
    if (g_gonepoll < WD_MIN_GONEPOLL_MS)     /* -sim only (armed refuses it): no busy wait */
        g_gonepoll = WD_MIN_GONEPOLL_MS;
    {
        /* the agent's working directory: the folder it lives in */
        char *s2;
        char tmp[MAX_PATH];
        lstrcpynA(tmp, g_agent, sizeof(tmp));
        s2 = strrchr(tmp, '\\');
        if (s2) { *s2 = '\0'; lstrcpynA(g_dir, tmp, sizeof(g_dir)); }
    }

    if (!g_sim) {
        HANDLE m = CreateMutexA(NULL, FALSE, MUTEX_NAME);
        DWORD e = GetLastError();
        if ((m && e == ERROR_ALREADY_EXISTS) || (!m && e == ERROR_ACCESS_DENIED)) {
            wd_log("agentwd %s (pid %lu): another agentwd already runs (%s is held) - this copy exits",
                   AGENTWD_VERSION, pid, MUTEX_NAME);
            return RC_RUNNING;
        }
        if (!m)
            wd_log("could not create %s (error %lu) - running without the one-copy guard",
                   MUTEX_NAME, (unsigned long)e);
    }
    ip = LoadLibraryA("iphlpapi.dll");
    if (ip)
        g_get_tcp_table = (get_tcp_table_t)GetProcAddress(ip, "GetTcpTable");
    if (!g_sim) {
        char f[24], p[24], r[24], g[24];
        wd_log("agentwd %s started (pid %lu): watching %s:%u; first look in %s, then every %s; "
               "recheck %s; gone-wait %s; agent %s%s",
               AGENTWD_VERSION, pid, g_look[0].image, (unsigned)g_look[0].port,
               fmt_ms(f, sizeof(f), first), fmt_ms(p, sizeof(p), g_period),
               fmt_ms(r, sizeof(r), g_recheck), fmt_ms(g, sizeof(g), g_gonewait), g_agent,
               g_get_tcp_table ? "" : " - NO TCP TABLE (iphlpapi), so a silent agent is never killed");
    }
    /* Only now, with the start line written: IDLE, and the FIRST process
     * Windows closes at shutdown or logoff (0x3FF is the highest level an
     * application may take; the agent has the default 0x280), so the watchdog
     * can never watch a shutdown close the agent and start it again. Resolved
     * at run time - it is NT-only, and this file must still load on 9x to say
     * so above. */
    SetPriorityClass(GetCurrentProcess(), IDLE_PRIORITY_CLASS);
    {
        set_shutdown_params_t ssp = (set_shutdown_params_t)GetProcAddress(
            GetModuleHandleA("kernel32.dll"), "SetProcessShutdownParameters");
        if (ssp)
            ssp(0x3FF, SHUTDOWN_NORETRY);
    }

    /* Sleep BEFORE the first look: at boot the agent listens ~16 s after it
     * starts, and the batch loop's look 1 s after boot killed a healthy one. */
    Sleep(first);
    for (;;) {
        look_result r1, r2;
        enum wd_action act;
        DWORD t1, apart;

        look(&g_look[0], &r1);
        if (r1.state != WD_OK) {
            t1 = GetTickCount();
            Sleep(g_recheck);
            apart = GetTickCount() - t1;
            look(&g_look[1], &r2);
            act = wd_decide(r1.state, r2.state);
            switch (act) {
            case WD_ACT_FALSE_ALARM:
                wd_log("first look: %s, second look %lu s later: serving - left alone",
                       wd_state_name(r1.state), (unsigned long)(g_recheck / 1000));
                wd_log("%s", r1.detail);
                break;
            case WD_ACT_UNKNOWN:
                wd_log("first look: %s, second look: no usable answer - left alone",
                       wd_state_name(r1.state));
                wd_log("%s", r2.detail);
                break;
            case WD_ACT_START:
                wd_log("first look: %s, second look: gone - starting it", wd_state_name(r1.state));
                wd_log("%s", r2.detail);
                start_agent();
                break;
            case WD_ACT_KILL_START:
                wd_log("listed but not listening on two looks %lu s apart - killing it",
                       (unsigned long)(g_recheck / 1000));
                wd_log("%s", r2.detail);
                kill_agent(g_look[1].image);
                start_agent();
                break;
            case WD_ACT_UNSETTLED:
                wd_log("first look: %s, second look: %s - not the same verdict twice, left alone",
                       wd_state_name(r1.state), wd_state_name(r2.state));
                wd_log("%s", r1.detail);
                wd_log("%s", r2.detail);
                break;
            default:
                break;
            }
            wd_log("  the looks took %lu and %lu ms, %lu ms apart",
                   (unsigned long)r1.ms, (unsigned long)r2.ms, (unsigned long)apart);
        }
        if (g_iterations > 0 && ++cycles >= g_iterations) {
            if (g_sim)
                wd_log("SIMEND");
            return 0;
        }
        Sleep(g_period);
    }
}
