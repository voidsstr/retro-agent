/* memlat9x - which of a fresh process's pages does the L2 cache serve?  READ-ONLY.
 *
 *   memlat9x [MB] [outfile]          MB default 24, outfile default C:\RETRO_AGENT\MEMLAT.TXT
 *
 * Why (2026-12-21, .243): the board's 82439HX has CC[ECE]=0 (read with pci9x 1.1 host), so
 * its 256 KB L2 caches only the first 64 MB of the 128 MB fitted. Whether that costs a game
 * anything depends on where Windows 98 puts a process's pages, which nothing on the box
 * reports. This measures it from ring 3, with nothing but loads and RDTSC:
 *
 *   commit MB of memory and touch every page; then, in groups of 16 pages (64 KB: inside the
 *   L2, far outside the 8 KB L1), read every 32-byte line of the group once to bring it in,
 *   and read it again timing each page. A page the L2 holds refills each line from the L2;
 *   a page above the cacheable limit refills each line from DRAM - about twice as slow on a
 *   P5 (blocking misses, no prefetch). The minimum over several trials with shifted groups
 *   is kept, so an interrupt or a direct-mapped L2 conflict cannot make a cached page look
 *   uncached on every trial.
 *
 * It writes nothing but its own output file and its own memory; no port I/O, no VxD, no
 * registry. Win32 only (KERNEL32 + USER32 for wsprintfA), no C runtime (see pci9x.c), all
 * large buffers static so no __chkstk_ms. RDTSC needs a Pentium (P5) or later.
 *
 * Build:
 *   i686-w64-mingw32-gcc -O1 -march=i586 -mwindows -nostdlib -e _start@0 \
 *       -o memlat9x.exe memlat9x.c -lkernel32 -luser32 -s
 */
#include <windows.h>

#define LINE      32
#define PAGE      4096
#define LINES     (PAGE / LINE)
#define GROUP     16
#define TRIALS    7
#define MAXPAGES  (64 * 256)        /* 64 MB */
#define NBUCKET   64                /* 64 buckets of 128 clocks */

static HANDLE g_out = INVALID_HANDLE_VALUE;
static char g_line[512];
static unsigned long g_min[MAXPAGES];
static unsigned long g_hist[NBUCKET + 1];

static void emit(const char *s)
{
    DWORD n;
    if (g_out == INVALID_HANDLE_VALUE) return;
    WriteFile(g_out, s, lstrlenA(s), &n, NULL);
    WriteFile(g_out, "\r\n", 2, &n, NULL);
    FlushFileBuffers(g_out);
}

static __inline__ unsigned long tsc_lo(void)
{
    unsigned long lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return lo;
}

/* one load per line; volatile so -O1 keeps every one */
static unsigned long touch_lines(const volatile unsigned long *p, int lines)
{
    unsigned long s = 0;
    int i;
    for (i = 0; i < lines; i++)
        s += p[i * (LINE / 4)];
    return s;
}

static unsigned long g_sink;

static const char *next_tok(const char *p, char *dst, int max)
{
    int i = 0;
    while (*p == ' ' || *p == '\t') p++;
    if (*p == '"') { p++; while (*p && *p != '"' && i < max - 1) dst[i++] = *p++; if (*p) p++; }
    else while (*p && *p != ' ' && *p != '\t' && i < max - 1) dst[i++] = *p++;
    dst[i] = 0;
    return p;
}

static int run(const char *cmd)
{
    char tok[MAX_PATH], path[MAX_PATH];
    const char *p = cmd;
    int mb = 24, npages, i, t, g, k;
    unsigned char *buf;
    unsigned long t0, t1, cal, thr, fast = 0, slow = 0, lo_q[4], hi_q[4];
    MEMORYSTATUS ms;

    path[0] = 0;
    for (;;) {
        p = next_tok(p, tok, sizeof(tok));
        if (!tok[0]) break;
        if (tok[0] >= '0' && tok[0] <= '9') {
            mb = 0;
            for (i = 0; tok[i] >= '0' && tok[i] <= '9'; i++) mb = mb * 10 + (tok[i] - '0');
        } else
            lstrcpynA(path, tok, sizeof(path));
    }
    if (mb < 1) mb = 1;
    if (mb > 64) mb = 64;
    if (!path[0]) lstrcpyA(path, "C:\\RETRO_AGENT\\MEMLAT.TXT");
    g_out = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS,
                        FILE_ATTRIBUTE_NORMAL | FILE_FLAG_WRITE_THROUGH, NULL);
    if (g_out == INVALID_HANDLE_VALUE) return 2;

    ms.dwLength = sizeof(ms);
    GlobalMemoryStatus(&ms);
    wsprintfA(g_line, "memlat9x 1.1 - L2 service per page of a fresh %d MB allocation (read-only)", mb);
    emit(g_line);
    wsprintfA(g_line, "ram: total %lu KB, avail %lu KB, load %lu%%",
              (unsigned long)(ms.dwTotalPhys / 1024), (unsigned long)(ms.dwAvailPhys / 1024),
              (unsigned long)ms.dwMemoryLoad);
    emit(g_line);

    npages = mb * 256;
    buf = (unsigned char *)VirtualAlloc(NULL, (DWORD)npages * PAGE, MEM_COMMIT | MEM_RESERVE,
                                        PAGE_READWRITE);
    if (!buf) { emit("VirtualAlloc failed"); return 3; }
    for (i = 0; i < npages; i++) {          /* commit physical pages: write each one */
        buf[(DWORD)i * PAGE] = (unsigned char)i;
        g_min[i] = 0xFFFFFFFFUL;
    }

    /* calibration: one page read twice, the second from the L1 */
    g_sink += touch_lines((const volatile unsigned long *)buf, LINES);
    t0 = tsc_lo();
    g_sink += touch_lines((const volatile unsigned long *)buf, LINES);
    t1 = tsc_lo();
    cal = t1 - t0;
    wsprintfA(g_line, "calibration: one page from the L1 = %lu clocks (%lu per line)", cal, cal / LINES);
    emit(g_line);

    for (t = 0; t < TRIALS; t++) {
        int shift = (t * 5) % GROUP;
        for (g = -shift; g < npages; g += GROUP) {
            int a = g < 0 ? 0 : g, b = g + GROUP > npages ? npages : g + GROUP;
            if (b <= a) continue;
            for (k = a; k < b; k++)         /* bring the group in */
                g_sink += touch_lines((const volatile unsigned long *)(buf + (DWORD)k * PAGE), LINES);
            for (k = a; k < b; k++) {       /* and time it, page by page */
                t0 = tsc_lo();
                g_sink += touch_lines((const volatile unsigned long *)(buf + (DWORD)k * PAGE), LINES);
                t1 = tsc_lo();
                if (t1 - t0 < g_min[k]) g_min[k] = t1 - t0;
            }
        }
    }

    for (i = 0; i < npages; i++) {
        unsigned long b = g_min[i] / 128;
        g_hist[b > NBUCKET ? NBUCKET : b]++;
    }
    emit("histogram: clocks per page (second read, min of 7) -> pages");
    for (i = 0; i <= NBUCKET; i++) {
        if (!g_hist[i]) continue;
        if (i == NBUCKET) wsprintfA(g_line, "  >=%5d : %lu", i * 128, g_hist[i]);
        else wsprintfA(g_line, "  %5d-%5d : %lu", i * 128, i * 128 + 127, g_hist[i]);
        emit(g_line);
    }

    /* The split. Clusters are runs of occupied 128-clock buckets above 2x the L1 calibration
       (the first pages are still in the L1 from the commit loop). With two or more clusters the
       split is the widest empty gap between them: the fast side is the L2, the slow side DRAM.
       With ONE cluster this run cannot say which it is - every page is served the same way -
       and it says so instead of guessing (1.0's "1.4 x the 10th percentile" did guess, and on
       .243 called a 95 % DRAM allocation 0 % slow). */
    {
        int lo_b = (int)((2 * cal) / 128) + 1, b, gap_at = -1, best_gap = 0, run_gap = 0,
            clusters = 0, in_c = 0, last_occ = -1;
        for (b = lo_b; b <= NBUCKET; b++) {
            if (g_hist[b]) {
                if (!in_c) {
                    clusters++;
                    if (last_occ >= 0 && run_gap > best_gap) { best_gap = run_gap; gap_at = last_occ; }
                }
                in_c = 1; last_occ = b; run_gap = 0;
            } else {
                if (in_c) run_gap = 0;
                in_c = 0; run_gap++;
            }
        }
        if (clusters < 2 || gap_at < 0) {
            wsprintfA(g_line, "ONE speed only above the L1 (%d cluster): this run cannot tell L2 from DRAM - "
                      "compare it with a run where all memory is known cacheable", clusters);
            emit(g_line);
            thr = 0;
        } else
            thr = (unsigned long)(gap_at + 1) * 128 + 64 * best_gap;
    }
    for (i = 0; i < 4; i++) lo_q[i] = hi_q[i] = 0;
    for (i = 0; i < npages; i++) {
        int q = i * 4 / npages;
        if (g_min[i] <= thr) { fast++; lo_q[q]++; } else { slow++; hi_q[q]++; }
    }
    if (thr) {
        wsprintfA(g_line, "split at %lu clocks/page (widest gap): %lu page(s) fast (L2), %lu page(s) slow (DRAM) = %lu%% slow",
                  thr, fast, slow, (slow * 100) / (unsigned long)npages);
        emit(g_line);
        for (i = 0; i < 4; i++) {
            wsprintfA(g_line, "  quarter %d of the allocation: %lu fast, %lu slow", i + 1, lo_q[i], hi_q[i]);
            emit(g_line);
        }
    }
    /* a strip of the raw values, for a person to read: first 64 pages */
    for (i = 0; i < 64 && i < npages; i += 8) {
        wsprintfA(g_line, "  page %4d: %5lu %5lu %5lu %5lu %5lu %5lu %5lu %5lu", i,
                  g_min[i], g_min[i + 1], g_min[i + 2], g_min[i + 3],
                  g_min[i + 4], g_min[i + 5], g_min[i + 6], g_min[i + 7]);
        emit(g_line);
    }
    wsprintfA(g_line, "done (sink %lu)", g_sink & 1);
    emit(g_line);
    VirtualFree(buf, 0, MEM_RELEASE);
    return 0;
}

void __stdcall start(void)
{
    char *c = GetCommandLineA();
    int rc;
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
    if (*c == '"') { c++; while (*c && *c != '"') c++; if (*c) c++; }
    else while (*c && *c != ' ') c++;
    rc = run(c);
    if (g_out != INVALID_HANDLE_VALUE) CloseHandle(g_out);
    ExitProcess(rc);
}
