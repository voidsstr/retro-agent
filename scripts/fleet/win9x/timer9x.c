/* timer9x - what does one call to each Win32 timer cost on this box?  READ-ONLY.
 *
 *   timer9x [calls] [outfile]        calls default 2000 (at most 20000),
 *                                     outfile default C:\RETRO_AGENT\TIMER9X.TXT
 *
 * Why (2026-12-21, .243): every Quake II profile of the Voodoo 2 lane (FX_V2_PROF, our
 * glide2x under three MiniGL builds, sound off) puts 3.4-3.6 % of the render thread on ONE
 * address, WINMM.DLL+0x62ca. On Windows 98 SE that is the return of timeGetTime's
 * VxDCall(0x04420000) - VTDAPI, a ring-0 trip. Only quake2.exe imports timeGetTime, and its
 * frame calls it a handful of times, so either each call is very slow on this box or the
 * profiler's 1 ms sampler is biased toward that return (a timer read that dispatches an
 * overdue timer tick would wake the sampler exactly there). This measures the first:
 *
 *   each timer is called N times back to back, every call timed alone with RDTSC; the
 *   minimum, median, mean and maximum clocks per call are printed, plus how many distinct
 *   values it returned (its granularity), first with the default timer resolution and again
 *   inside timeBeginPeriod(1) - the 1 ms rate Quake II and the profiler both ask for.
 *   RDTSC is calibrated against QueryPerformanceCounter over about 200 ms.
 *
 * It writes nothing but its own output file; no port I/O, no registry. timeBeginPeriod is
 * always paired with timeEndPeriod. Win32 only (KERNEL32, USER32 for wsprintfA, WINMM; libgcc for 64-bit division), no
 * C runtime (see pci9x.c), large buffers static so no __chkstk_ms. RDTSC needs a P5 or later.
 *
 * Build:
 *   i686-w64-mingw32-gcc -O1 -march=i586 -mwindows -nostdlib -e _start@0 -Wall \
 *       -o timer9x.exe timer9x.c -lkernel32 -luser32 -lwinmm -lgcc -s
 */
#include <windows.h>
#include <mmsystem.h>

#define MAXCALLS 20000

static HANDLE g_out = INVALID_HANDLE_VALUE;
static char g_line[512];
static unsigned long g_clk[MAXCALLS];
static DWORD g_val[MAXCALLS];

static void emit(const char *s)
{
    DWORD n;
    if (g_out == INVALID_HANDLE_VALUE) return;
    WriteFile(g_out, s, lstrlenA(s), &n, NULL);
}

static __inline__ unsigned long long rdtsc(void)
{
    unsigned long lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((unsigned long long)hi << 32) | lo;
}

/* shell sort: an insertion sort of 20000 values is too slow on a P5 */
static void sort_ul(unsigned long *a, int n)
{
    int gap, i, j;
    for (gap = n / 2; gap > 0; gap /= 2)
        for (i = gap; i < n; i++) {
            unsigned long t = a[i];
            for (j = i; j >= gap && a[j - gap] > t; j -= gap) a[j] = a[j - gap];
            a[j] = t;
        }
}

static unsigned long g_rdtsc_khz;   /* RDTSC clocks per millisecond */

static void calibrate(void)
{
    LARGE_INTEGER f, q0, q1;
    unsigned long long t0, t1;
    if (!QueryPerformanceFrequency(&f) || f.QuadPart == 0) { g_rdtsc_khz = 0; return; }
    QueryPerformanceCounter(&q0); t0 = rdtsc();
    Sleep(200);
    QueryPerformanceCounter(&q1); t1 = rdtsc();
    {
        unsigned long long dq = (unsigned long long)(q1.QuadPart - q0.QuadPart);
        unsigned long long dt = t1 - t0;
        /* clocks per ms = dt / (dq / f * 1000) = dt * f / (dq * 1000) */
        if (dq == 0) { g_rdtsc_khz = 0; return; }
        g_rdtsc_khz = (unsigned long)((dt * (unsigned long long)f.QuadPart) / (dq * 1000ULL));
    }
}

/* ns for a clock count, integer math */
static unsigned long ns_of(unsigned long clk)
{
    if (!g_rdtsc_khz) return 0;
    return (unsigned long)(((unsigned long long)clk * 1000000ULL) / g_rdtsc_khz);
}

static void report(const char *name, int n, int distinct, unsigned long long first, unsigned long long last)
{
    unsigned long long sum = 0;
    int i;
    for (i = 0; i < n; i++) sum += g_clk[i];
    sort_ul(g_clk, n);
    {
        unsigned long mean = (unsigned long)(sum / (unsigned long long)n);
        unsigned long p99 = g_clk[(n * 99) / 100];
        wsprintfA(g_line, "%-26s calls %5d  clocks min %6lu med %6lu mean %7lu p99 %7lu max %8lu"
                  "  (mean %lu ns)  distinct values %d over %lu ms\r\n",
                  name, n, g_clk[0], g_clk[n / 2], mean, p99, g_clk[n - 1], ns_of(mean),
                  distinct, g_rdtsc_khz ? (unsigned long)((last - first) / g_rdtsc_khz) : 0UL);
        emit(g_line);
    }
}

static void bench_tgt(int n, const char *name)
{
    int i, distinct = 1;
    unsigned long long a, b, first = rdtsc();
    for (i = 0; i < n; i++) {
        a = rdtsc(); g_val[i] = timeGetTime(); b = rdtsc();
        g_clk[i] = (unsigned long)(b - a);
    }
    for (i = 1; i < n; i++) if (g_val[i] != g_val[i - 1]) distinct++;
    report(name, n, distinct, first, rdtsc());
}

static void bench_gtc(int n, const char *name)
{
    int i, distinct = 1;
    unsigned long long a, b, first = rdtsc();
    for (i = 0; i < n; i++) {
        a = rdtsc(); g_val[i] = GetTickCount(); b = rdtsc();
        g_clk[i] = (unsigned long)(b - a);
    }
    for (i = 1; i < n; i++) if (g_val[i] != g_val[i - 1]) distinct++;
    report(name, n, distinct, first, rdtsc());
}

static void bench_qpc(int n, const char *name)
{
    int i, distinct = 1;
    LARGE_INTEGER q;
    unsigned long long a, b, first = rdtsc();
    for (i = 0; i < n; i++) {
        a = rdtsc(); QueryPerformanceCounter(&q); b = rdtsc();
        g_clk[i] = (unsigned long)(b - a);
        g_val[i] = (DWORD)q.LowPart;
    }
    for (i = 1; i < n; i++) if (g_val[i] != g_val[i - 1]) distinct++;
    report(name, n, distinct, first, rdtsc());
}

static void bench_empty(int n, const char *name)
{
    int i;
    unsigned long long a, b, first = rdtsc();
    for (i = 0; i < n; i++) {
        a = rdtsc(); b = rdtsc();
        g_clk[i] = (unsigned long)(b - a);
    }
    report(name, n, 0, first, rdtsc());
}

static int parse_int(const char *s, int *out)
{
    int v = 0, any = 0;
    while (*s >= '0' && *s <= '9') { v = v * 10 + (*s - '0'); s++; any = 1; if (v > 1000000) return 0; }
    if (!any || *s) return 0;
    *out = v; return 1;
}

void __stdcall start(void)
{
    char *cmd = GetCommandLineA(), *p, argv[3][260];
    int argc = 0, n = 2000;
    const char *outname = "C:\\RETRO_AGENT\\TIMER9X.TXT";
    LARGE_INTEGER f;
    TIMECAPS tc;

    /* split the command line: skip argv[0], then at most two tokens */
    p = cmd;
    if (*p == '"') { p++; while (*p && *p != '"') p++; if (*p) p++; }
    else while (*p && *p != ' ' && *p != '\t') p++;
    while (argc < 3) {
        int k = 0;
        while (*p == ' ' || *p == '\t') p++;
        if (!*p) break;
        while (*p && *p != ' ' && *p != '\t' && k < 259) argv[argc][k++] = *p++;
        argv[argc][k] = 0; argc++;
    }
    if (argc >= 1 && !parse_int(argv[0], &n)) n = -1;
    if (argc >= 2) outname = argv[1];
    if (n < 10 || n > MAXCALLS) n = 2000;

    g_out = CreateFileA(outname, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS,
                        FILE_ATTRIBUTE_NORMAL, NULL);
    if (g_out == INVALID_HANDLE_VALUE) ExitProcess(2);

    emit("timer9x 1.0 - per-call cost of the Win32 timers (READ-ONLY)\r\n");
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_ABOVE_NORMAL);
    calibrate();
    QueryPerformanceFrequency(&f);
    wsprintfA(g_line, "rdtsc %lu clocks/ms (~%lu MHz), QPC frequency %lu Hz\r\n",
              g_rdtsc_khz, g_rdtsc_khz / 1000, (unsigned long)f.LowPart);
    emit(g_line);
    if (timeGetDevCaps(&tc, sizeof tc) == TIMERR_NOERROR) {
        wsprintfA(g_line, "timeGetDevCaps period min %u max %u ms\r\n", tc.wPeriodMin, tc.wPeriodMax);
        emit(g_line);
    }

    emit("-- default timer resolution\r\n");
    bench_empty(n, "rdtsc pair (overhead)");
    bench_tgt(n, "timeGetTime");
    bench_gtc(n, "GetTickCount");
    bench_qpc(n, "QueryPerformanceCounter");

    if (timeBeginPeriod(1) == TIMERR_NOERROR) {
        emit("-- inside timeBeginPeriod(1)\r\n");
        Sleep(50);
        bench_tgt(n, "timeGetTime");
        bench_gtc(n, "GetTickCount");
        bench_qpc(n, "QueryPerformanceCounter");
        timeEndPeriod(1);
    } else emit("timeBeginPeriod(1) refused\r\n");

    emit("done\r\n");
    CloseHandle(g_out);
    ExitProcess(0);
}
