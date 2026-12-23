/*
 * cpuloop.c - a FIXED CPU workload timed several ways, and XP's own system counters read without WMI
 * (cswarm step, .124, clean-room lane, 2026-12-23; v2).
 *
 * Why. Counter-Strike's timedemo on .124 (Athlon XP 2400+, 255 MB, XP SP3) runs at half speed after a
 * reboot, after an ICD swap and after a Serious Sam TSE run, and climbs back over several runs. Two of
 * the candidates are about the CPU itself, not the graphics stack: another process or a driver taking
 * CPU time, and the board slowing the CPU down (STPCLK throttling). The step runs this in every read set
 * around every cell (README.md).
 *
 * MODE 1 - `cpuloop.exe [iters]`: the loop. The workload is fixed: ITERS steps of an integer LCG feeding
 * an x87 multiply-add chain. Both chains are serial (each step needs the one before), so the time is set
 * by instruction latency, not by memory or cache: no data beyond a few stack slots. It runs twice, at
 * THREAD_PRIORITY_NORMAL and then at THREAD_PRIORITY_TIME_CRITICAL (priority 15 in a normal-class
 * process: every normal thread waits). For each run (prefix n_ normal, c_ time-critical) it prints:
 *   wall_us     the run's length by QueryPerformanceCounter
 *   tsc         RDTSC cycles over the run
 *   cpu_us      this process's own CPU time over the run (GetProcessTimes, kernel + user; XP counts it
 *               in clock ticks, 15.6 ms, so about 3 % of a 0.5 s run)
 *   idle_us kern_us user_us   the whole system's times over the run (GetSystemTimes, resolved with
 *               GetProcAddress; kern INCLUDES idle, as NT reports it). "na" when unavailable.
 *   dpc_us intr_us intr_n     time the system spent in DPCs and in interrupt service, and the number of
 *               interrupts, over the run (NtQuerySystemInformation class 8, below). XP charges DPC and
 *               interrupt time to NO thread: it is inside kern_us but never inside cpu_us. "na" if absent.
 *   mhz         tsc / wall: the TSC's rate in MHz
 * The line also gives qpf, the QueryPerformanceCounter rate: 3579545 on XP's ACPI HAL (the ACPI PM
 * timer, which does not depend on the CPU's clock). Any other rate means "wall" may follow the CPU clock.
 * Before the first run and after the second it reads the system counters (MODE 2) and prints them as
 * "ctr v2 at=start" and "ctr v2 at=end".
 *
 * How to read the loop (measurements only - nothing here decides). The work is the same every time, so a
 * slower run means the CPU gave it fewer cycles per wall second, and there are three ways that happens:
 *   - another THREAD had the CPU (contention): the normal run's wall goes up, its own cpu_us falls below
 *     wall, the system's busy time beyond the loop's (kern + user - idle - cpu_us) rises, and the
 *     time-critical run - which no normal thread can pre-empt - stays near its usual time;
 *   - INTERRUPTS or DPCs took it (a driver): wall goes up at BOTH priorities, cpu_us falls below wall
 *     (that time is charged to no thread) and dpc_us / intr_us rise by about the difference;
 *   - the CPU ITSELF ran slower (STPCLK throttling, a clock change): wall goes up at BOTH priorities while
 *     cpu_us stays ~ wall, nothing else is busy and dpc_us / intr_us do not account for it.
 *   The TSC does not tell throttling apart by itself: the K7's TSC counts core clocks, and whether a Stop
 *   Grant cycle on this board stops it, slows it or leaves it running is not known here - so mhz may drop
 *   with the clock (tsc about the same, wall up) or stay put (tsc up with wall). The third signature holds
 *   either way; mhz only adds which of the two it was.
 *
 * MODE 2 - `cpuloop.exe ctr`: ONE read of the system counters, no loop: "ctr v2 at=only ...". It starts no
 * WMI provider (the reason it exists: every wmic read starts wmiprvse.exe when it is not running, and
 * the bench's quiesce kills it before every cell, so a wmic read's own page reads land in whatever it is
 * meant to measure). The fields, all straight from the kernel:
 *   qpc tick_ms           the raw QueryPerformanceCounter value (the interval between two reads, in any
 *                         two processes, is a qpc difference / qpf) and GetTickCount (ms since boot)
 *   sppi ncpu cpu_*       NtQuerySystemInformation(SystemProcessorPerformanceInformation = 8), summed over
 *                         the processors, in 100 ns: idle, kern (includes idle, dpc and intr), user, dpc,
 *                         intr; intr_count. sppi=1 when read
 *   gst_*                 GetSystemTimes (100 ns), which XP computes from the same class: a check of it
 *   spi spi_len           NtQuerySystemInformation(SystemPerformanceInformation = 2): spi=1 and the length
 *                         the kernel accepted, or spi=0 and the NTSTATUS in hex
 *   (then, from class 2, in pages of 4 KB or as counts since boot)
 *   avail_pages commit_pages commit_limit           memory: AvailableBytes / CommittedBytes / CommitLimit
 *   faults cow_faults trans_faults cache_trans dz_faults   page faults by kind (all, copy-on-write,
 *                         transition = soft, from the standby or modified list; cache; demand zero)
 *   pages_in page_reads   hard faults: pages read in, and the read operations ("Pages Input" and
 *                         "Page Reads" in perfmon: the same totals Win32_PerfRawData_PerfOS_Memory gives)
 *   cache_reads cache_ios dirty_pages_out dirty_writes mapped_pages_out mapped_writes   paging I/O out
 *   ppool_pages nppool_pages ppool_allocs ppool_frees nppool_allocs nppool_frees   the two pools
 *   free_ptes syscache_res ppool_res drv_res code_res   free system PTEs; RESIDENT system cache, paged
 *                         pool, driver and kernel code pages (the system working set's parts)
 *   cc_copy_wait cc_copy_wait_miss cc_readahead_ios cc_lazy_ios cc_lazy_pages   the cache manager
 *   io_rd_ops io_wr_ops io_rd_kb io_wr_kb ctx_switches syscalls
 *   gms_avail_kb gms_load GlobalMemoryStatusEx (GetProcAddress; GlobalMemoryStatus when absent): XP's
 *                         kernel32 takes its available memory from the same class-2 field, so
 *                         avail_pages * 4 must equal gms_avail_kb (read microseconds apart) - the check, on
 *                         the box itself, that the class-2 layout below is XP's
 * The class-2 structure is NT 5.1's SYSTEM_PERFORMANCE_INFORMATION (0x138 bytes; offsets asserted below).
 * A kernel that wants a longer buffer says so (STATUS_INFO_LENGTH_MISMATCH and the length): it is asked
 * again with that length, up to 1024 bytes, and only the fields of the 5.1 layout are printed.
 *
 * It runs its process at NORMAL_PRIORITY_CLASS in MODE 1 (a child of the agent inherits a below-normal
 * class) and prints the class it found (pclass_was, hex: 20 normal, 4000 below normal). MODE 2 changes
 * nothing about its process.
 *
 * Output: MODE 1 prints "ctr v2 at=start ...", "cpuloop v2 ...", "ctr v2 at=end ..." (all measured first,
 * printed after); MODE 2 one "ctr v2 at=only ..." line. Exit 0; 2 on a bad argument (a usage line).
 * Printing: mingw-w64 builds with __USE_MINGW_ANSI_STDIO=1 by default (set again below), so printf is
 * mingw's own, linked into the exe: it formats %llu itself and writes through msvcrt's fputc/vfprintf -
 * XP msvcrt.dll's printf never sees a %ll.
 * Pure Win32 + the CRT; imports from kernel32.dll and msvcrt.dll only (ntdll's NtQuerySystemInformation
 * and kernel32's GetSystemTimes and GlobalMemoryStatusEx are resolved with GetProcAddress, so none of
 * them can stop the load).
 * Build (build.sh, README.md): i686-w64-mingw32-gcc -O2 -march=pentium3 -mtune=pentium4 -Wall -Wextra
 *   -o cpuloop.exe cpuloop.c -s -Wl,--no-insert-timestamp   (mingw's default PE subsystem 4.0 loads on XP;
 *   no SSE2 anywhere, XP SP3 imports only: exechk.py)
 */
#define __USE_MINGW_ANSI_STDIO 1
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>

#define CPULOOP_VERSION 2
#define ITERS 100000000UL           /* ~0.5 s on a 2.0 GHz Athlon XP at ~10 cycles a step */
#define ITERS_MIN 1000000UL
#define ITERS_MAX 400000000UL       /* a mistyped argument cannot hold the CPU for long */
#define MAX_CPUS 32
#define SPI_BUF 1024

typedef BOOL (WINAPI *GetSystemTimes_t)(LPFILETIME, LPFILETIME, LPFILETIME);
typedef LONG (WINAPI *NtQSI_t)(ULONG, PVOID, ULONG, PULONG);
typedef BOOL (WINAPI *GlobalMemoryStatusEx_t)(LPMEMORYSTATUSEX);
#define ST_INFO_LENGTH_MISMATCH ((LONG)0xC0000004L)

/* SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION (class 8), one per processor */
struct sppi_rec {
    LARGE_INTEGER idle, kernel, user, dpc, intr;    /* 100 ns; kernel includes idle, dpc and intr */
    ULONG intr_count;
};
_Static_assert(sizeof(struct sppi_rec) == 48, "class 8 record is 48 bytes on x86");

/* SYSTEM_PERFORMANCE_INFORMATION (class 2), the NT 5.1 layout */
struct spi_rec {
    LARGE_INTEGER IdleProcessTime;
    LARGE_INTEGER IoReadTransferCount, IoWriteTransferCount, IoOtherTransferCount;
    ULONG IoReadOperationCount, IoWriteOperationCount, IoOtherOperationCount;
    ULONG AvailablePages, CommittedPages, CommitLimit, PeakCommitment;
    ULONG PageFaultCount, CopyOnWriteCount, TransitionCount, CacheTransitionCount, DemandZeroCount;
    ULONG PageReadCount, PageReadIoCount, CacheReadCount, CacheIoCount;
    ULONG DirtyPagesWriteCount, DirtyWriteIoCount, MappedPagesWriteCount, MappedWriteIoCount;
    ULONG PagedPoolPages, NonPagedPoolPages, PagedPoolAllocs, PagedPoolFrees, NonPagedPoolAllocs, NonPagedPoolFrees;
    ULONG FreeSystemPtes, ResidentSystemCodePage, TotalSystemDriverPages, TotalSystemCodePages;
    ULONG NonPagedPoolLookasideHits, PagedPoolLookasideHits, AvailablePagedPoolPages;
    ULONG ResidentSystemCachePage, ResidentPagedPoolPage, ResidentSystemDriverPage;
    ULONG CcFastReadNoWait, CcFastReadWait, CcFastReadResourceMiss, CcFastReadNotPossible;
    ULONG CcFastMdlReadNoWait, CcFastMdlReadWait, CcFastMdlReadResourceMiss, CcFastMdlReadNotPossible;
    ULONG CcMapDataNoWait, CcMapDataWait, CcMapDataNoWaitMiss, CcMapDataWaitMiss;
    ULONG CcPinMappedDataCount, CcPinReadNoWait, CcPinReadWait, CcPinReadNoWaitMiss, CcPinReadWaitMiss;
    ULONG CcCopyReadNoWait, CcCopyReadWait, CcCopyReadNoWaitMiss, CcCopyReadWaitMiss;
    ULONG CcMdlReadNoWait, CcMdlReadWait, CcMdlReadNoWaitMiss, CcMdlReadWaitMiss;
    ULONG CcReadAheadIos, CcLazyWriteIos, CcLazyWritePages, CcDataFlushes, CcDataPages;
    ULONG ContextSwitches, FirstLevelTbFills, SecondLevelTbFills, SystemCalls;
};
_Static_assert(sizeof(struct spi_rec) == 0x138, "NT 5.1 SYSTEM_PERFORMANCE_INFORMATION is 0x138 bytes");
_Static_assert(offsetof(struct spi_rec, IoReadOperationCount) == 32, "layout");
_Static_assert(offsetof(struct spi_rec, AvailablePages) == 44, "layout");
_Static_assert(offsetof(struct spi_rec, PageFaultCount) == 60, "layout");
_Static_assert(offsetof(struct spi_rec, PageReadCount) == 80, "layout");
_Static_assert(offsetof(struct spi_rec, PagedPoolPages) == 112, "layout");
_Static_assert(offsetof(struct spi_rec, ResidentSystemCachePage) == 164, "layout");
_Static_assert(offsetof(struct spi_rec, CcCopyReadNoWait) == 244, "layout");
_Static_assert(offsetof(struct spi_rec, CcReadAheadIos) == 276, "layout");
_Static_assert(offsetof(struct spi_rec, ContextSwitches) == 296, "layout");
_Static_assert(offsetof(struct spi_rec, SystemCalls) == 308, "layout");

struct sys_api {
    GetSystemTimes_t gst;
    NtQSI_t qsi;
    GlobalMemoryStatusEx_t gmsx;
};

struct cpu_sum {                    /* class 8 summed over the processors */
    int ok;
    unsigned ncpu;
    unsigned long long idle, kern, user, dpc, intr, intr_n;
};

struct ctr {
    LARGE_INTEGER qpc;
    DWORD tick;
    struct cpu_sum cpu;
    int gst_ok;
    unsigned long long gst_idle, gst_kern, gst_user;
    int spi_ok;
    LONG spi_status;
    ULONG spi_len;
    struct spi_rec spi;
    unsigned long gms_avail_kb, gms_load;
};

struct meas {
    double wall_us;
    unsigned long long tsc;
    double cpu_us;
    int have_sys;
    double idle_us, kern_us, user_us;
    int have_cpu;
    double dpc_us, intr_us;
    unsigned long long intr_n;
    unsigned x;
    double d;
};

static unsigned long long ft64(const FILETIME *f)
{
    return ((unsigned long long)f->dwHighDateTime << 32) | f->dwLowDateTime;
}

static unsigned long long rdtsc(void)
{
    unsigned lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((unsigned long long)hi << 32) | lo;
}

/* The workload. noinline: the same code runs at both priorities. */
static void __attribute__((noinline)) work(unsigned long n, unsigned *xo, double *dout)
{
    unsigned x = 12345u;
    double d = 1.0;
    unsigned long i;
    for (i = 0; i < n; i++) {
        x = x * 1664525u + 1013904223u;
        d = d * 0.9999999 + (double)(int)(x >> 24) * 1e-6;
    }
    *xo = x;
    *dout = d;
}

static void read_cpu_sum(const struct sys_api *api, struct cpu_sum *s)
{
    static struct sppi_rec buf[MAX_CPUS];
    ULONG got = 0;
    unsigned i;

    memset(s, 0, sizeof(*s));
    if (!api->qsi || api->qsi(8, buf, sizeof(buf), &got) < 0 || got < sizeof(buf[0]))
        return;
    s->ncpu = (unsigned)(got / sizeof(buf[0]));
    if (s->ncpu > MAX_CPUS)
        s->ncpu = MAX_CPUS;
    for (i = 0; i < s->ncpu; i++) {
        s->idle += (unsigned long long)buf[i].idle.QuadPart;
        s->kern += (unsigned long long)buf[i].kernel.QuadPart;
        s->user += (unsigned long long)buf[i].user.QuadPart;
        s->dpc += (unsigned long long)buf[i].dpc.QuadPart;
        s->intr += (unsigned long long)buf[i].intr.QuadPart;
        s->intr_n += buf[i].intr_count;
    }
    s->ok = 1;
}

static void read_ctr(const struct sys_api *api, struct ctr *c)
{
    static union { struct spi_rec r; unsigned char b[SPI_BUF]; LONGLONG align; } u;
    FILETIME si, sk, su;
    MEMORYSTATUS ms;
    MEMORYSTATUSEX mx;
    ULONG len = sizeof(struct spi_rec), got = 0;
    LONG st = -1;
    int tries;

    memset(c, 0, sizeof(*c));
    QueryPerformanceCounter(&c->qpc);
    c->tick = GetTickCount();
    read_cpu_sum(api, &c->cpu);
    if (api->gst && api->gst(&si, &sk, &su)) {
        c->gst_ok = 1;
        c->gst_idle = ft64(&si);
        c->gst_kern = ft64(&sk);
        c->gst_user = ft64(&su);
    }
    if (api->qsi) {
        for (tries = 0; tries < 3; tries++) {
            memset(&u, 0, sizeof(u));
            got = 0;
            st = api->qsi(2, &u, len, &got);
            if (st != ST_INFO_LENGTH_MISMATCH)
                break;
            /* a longer layout: ask again with the length it names (else the whole buffer) */
            len = (got > len && got <= SPI_BUF) ? got : (len < SPI_BUF ? SPI_BUF : len);
        }
        c->spi_status = st;
        c->spi_len = len;
        if (st >= 0) {
            c->spi_ok = 1;
            memcpy(&c->spi, &u.r, sizeof(c->spi));
        }
    } else {
        c->spi_status = -1;
    }
    memset(&mx, 0, sizeof(mx));
    mx.dwLength = sizeof(mx);
    if (api->gmsx && api->gmsx(&mx)) {         /* the 64-bit form: GlobalMemoryStatus caps at 2 GB */
        c->gms_avail_kb = (unsigned long)(mx.ullAvailPhys / 1024);
        c->gms_load = mx.dwMemoryLoad;
    } else {
        memset(&ms, 0, sizeof(ms));
        ms.dwLength = sizeof(ms);
        GlobalMemoryStatus(&ms);
        c->gms_avail_kb = (unsigned long)(ms.dwAvailPhys / 1024);
        c->gms_load = ms.dwMemoryLoad;
    }
}

static void print_ctr(const char *at, const struct ctr *c, long long qpf)
{
    const struct spi_rec *p = &c->spi;
    printf("ctr v%d at=%s qpf=%lld qpc=%lld tick_ms=%lu", CPULOOP_VERSION, at, qpf, (long long)c->qpc.QuadPart,
           (unsigned long)c->tick);
    if (c->cpu.ok)
        printf(" sppi=1 ncpu=%u cpu_idle=%llu cpu_kern=%llu cpu_user=%llu cpu_dpc=%llu cpu_intr=%llu intr_count=%llu",
               c->cpu.ncpu, c->cpu.idle, c->cpu.kern, c->cpu.user, c->cpu.dpc, c->cpu.intr, c->cpu.intr_n);
    else
        printf(" sppi=0");
    if (c->gst_ok)
        printf(" gst_idle=%llu gst_kern=%llu gst_user=%llu", c->gst_idle, c->gst_kern, c->gst_user);
    if (c->spi_ok) {
        printf(" spi=1 spi_len=%lu", (unsigned long)c->spi_len);
        printf(" avail_pages=%lu commit_pages=%lu commit_limit=%lu", p->AvailablePages, p->CommittedPages,
               p->CommitLimit);
        printf(" faults=%lu cow_faults=%lu trans_faults=%lu cache_trans=%lu dz_faults=%lu", p->PageFaultCount,
               p->CopyOnWriteCount, p->TransitionCount, p->CacheTransitionCount, p->DemandZeroCount);
        printf(" pages_in=%lu page_reads=%lu cache_reads=%lu cache_ios=%lu", p->PageReadCount, p->PageReadIoCount,
               p->CacheReadCount, p->CacheIoCount);
        printf(" dirty_pages_out=%lu dirty_writes=%lu mapped_pages_out=%lu mapped_writes=%lu", p->DirtyPagesWriteCount,
               p->DirtyWriteIoCount, p->MappedPagesWriteCount, p->MappedWriteIoCount);
        printf(" ppool_pages=%lu nppool_pages=%lu ppool_allocs=%lu ppool_frees=%lu nppool_allocs=%lu nppool_frees=%lu",
               p->PagedPoolPages, p->NonPagedPoolPages, p->PagedPoolAllocs, p->PagedPoolFrees, p->NonPagedPoolAllocs,
               p->NonPagedPoolFrees);
        printf(" free_ptes=%lu syscache_res=%lu ppool_res=%lu drv_res=%lu code_res=%lu", p->FreeSystemPtes,
               p->ResidentSystemCachePage, p->ResidentPagedPoolPage, p->ResidentSystemDriverPage,
               p->ResidentSystemCodePage);
        printf(" cc_copy_wait=%lu cc_copy_wait_miss=%lu cc_readahead_ios=%lu cc_lazy_ios=%lu cc_lazy_pages=%lu",
               p->CcCopyReadWait, p->CcCopyReadWaitMiss, p->CcReadAheadIos, p->CcLazyWriteIos, p->CcLazyWritePages);
        printf(" io_rd_ops=%lu io_wr_ops=%lu io_rd_kb=%llu io_wr_kb=%llu ctx_switches=%lu syscalls=%lu",
               p->IoReadOperationCount, p->IoWriteOperationCount,
               (unsigned long long)p->IoReadTransferCount.QuadPart / 1024,
               (unsigned long long)p->IoWriteTransferCount.QuadPart / 1024, p->ContextSwitches, p->SystemCalls);
    } else {
        printf(" spi=0 spi_status=%08lx", (unsigned long)c->spi_status);
    }
    printf(" gms_avail_kb=%lu gms_load=%lu\n", c->gms_avail_kb, c->gms_load);
}

static void measure(unsigned long n, const struct sys_api *api, struct meas *m)
{
    LARGE_INTEGER f, q0, q1;
    FILETIME c0, e0, k0, u0, c1, e1, k1, u1;
    FILETIME si0, sk0, su0, si1, sk1, su1;
    struct cpu_sum s0, s1;
    unsigned long long t0, t1;
    int sys0;

    QueryPerformanceFrequency(&f);
    read_cpu_sum(api, &s0);
    sys0 = api->gst != NULL && api->gst(&si0, &sk0, &su0);
    GetProcessTimes(GetCurrentProcess(), &c0, &e0, &k0, &u0);
    QueryPerformanceCounter(&q0);
    t0 = rdtsc();
    work(n, &m->x, &m->d);
    t1 = rdtsc();
    QueryPerformanceCounter(&q1);
    GetProcessTimes(GetCurrentProcess(), &c1, &e1, &k1, &u1);
    m->have_sys = sys0 && api->gst(&si1, &sk1, &su1);
    read_cpu_sum(api, &s1);

    m->wall_us = f.QuadPart > 0 ? (double)(q1.QuadPart - q0.QuadPart) * 1e6 / (double)f.QuadPart : 0.0;
    m->tsc = t1 - t0;
    m->cpu_us = (double)((ft64(&k1) - ft64(&k0)) + (ft64(&u1) - ft64(&u0))) / 10.0;
    if (m->have_sys) {
        m->idle_us = (double)(ft64(&si1) - ft64(&si0)) / 10.0;
        m->kern_us = (double)(ft64(&sk1) - ft64(&sk0)) / 10.0;
        m->user_us = (double)(ft64(&su1) - ft64(&su0)) / 10.0;
    } else {
        m->idle_us = m->kern_us = m->user_us = 0.0;
    }
    m->have_cpu = s0.ok && s1.ok;
    if (m->have_cpu) {
        m->dpc_us = (double)(s1.dpc - s0.dpc) / 10.0;
        m->intr_us = (double)(s1.intr - s0.intr) / 10.0;
        m->intr_n = s1.intr_n - s0.intr_n;
    } else {
        m->dpc_us = m->intr_us = 0.0;
        m->intr_n = 0;
    }
}

static void print_meas(const char *p, const struct meas *m)
{
    double mhz = m->wall_us > 0.0 ? (double)m->tsc / m->wall_us : 0.0;
    printf(" %s_wall_us=%.0f %s_tsc=%llu %s_cpu_us=%.0f", p, m->wall_us, p, m->tsc, p, m->cpu_us);
    if (m->have_sys)
        printf(" %s_idle_us=%.0f %s_kern_us=%.0f %s_user_us=%.0f", p, m->idle_us, p, m->kern_us, p, m->user_us);
    else
        printf(" %s_idle_us=na %s_kern_us=na %s_user_us=na", p, p, p);
    if (m->have_cpu)
        printf(" %s_dpc_us=%.0f %s_intr_us=%.0f %s_intr_n=%llu", p, m->dpc_us, p, m->intr_us, p, m->intr_n);
    else
        printf(" %s_dpc_us=na %s_intr_us=na %s_intr_n=na", p, p, p);
    printf(" %s_mhz=%.2f", p, mhz);
}

int main(int argc, char **argv)
{
    unsigned long n = ITERS;
    struct sys_api api;
    HMODULE k32, ntdll;
    struct meas mn, mc;
    static struct ctr c0, c1;
    LARGE_INTEGER f;
    HANDLE th = GetCurrentThread();
    int prio_ok, ctr_only = 0;
    DWORD pclass_was;

    if (argc > 1 && strcmp(argv[1], "ctr") == 0 && argc == 2) {
        ctr_only = 1;
    } else if (argc > 1) {
        char *end = NULL;
        unsigned long v = strtoul(argv[1], &end, 10);
        if (argc > 2 || end == argv[1] || *end != '\0' || v < ITERS_MIN || v > ITERS_MAX) {
            printf("cpuloop v%d usage: cpuloop.exe [iters %lu..%lu] | cpuloop.exe ctr\n", CPULOOP_VERSION,
                   ITERS_MIN, ITERS_MAX);
            return 2;
        }
        n = v;
    }
    k32 = GetModuleHandleA("kernel32.dll");
    ntdll = GetModuleHandleA("ntdll.dll");
    api.gst = k32 ? (GetSystemTimes_t)(void *)GetProcAddress(k32, "GetSystemTimes") : NULL;
    api.qsi = ntdll ? (NtQSI_t)(void *)GetProcAddress(ntdll, "NtQuerySystemInformation") : NULL;
    api.gmsx = k32 ? (GlobalMemoryStatusEx_t)(void *)GetProcAddress(k32, "GlobalMemoryStatusEx") : NULL;
    QueryPerformanceFrequency(&f);

    if (ctr_only) {
        read_ctr(&api, &c0);
        print_ctr("only", &c0, (long long)f.QuadPart);
        fflush(stdout);
        return 0;
    }
    /* the agent may run below normal, and a child inherits that: run at NORMAL, and say what it was */
    pclass_was = GetPriorityClass(GetCurrentProcess());
    SetPriorityClass(GetCurrentProcess(), NORMAL_PRIORITY_CLASS);

    read_ctr(&api, &c0);
    SetThreadPriority(th, THREAD_PRIORITY_NORMAL);
    measure(n, &api, &mn);
    prio_ok = SetThreadPriority(th, THREAD_PRIORITY_TIME_CRITICAL) ? 1 : 0;
    measure(n, &api, &mc);
    SetThreadPriority(th, THREAD_PRIORITY_NORMAL);
    read_ctr(&api, &c1);

    print_ctr("start", &c0, (long long)f.QuadPart);
    printf("cpuloop v%d iters=%lu qpf=%lld gst=%d sppi=%d crit=%d pclass_was=%lx", CPULOOP_VERSION, n,
           (long long)f.QuadPart, api.gst != NULL, mn.have_cpu, prio_ok, (unsigned long)pclass_was);
    print_meas("n", &mn);
    print_meas("c", &mc);
    /* the result, so the work cannot be optimised away: the same on every run of a given iters, and
       the two runs must agree (same=1) */
    printf(" chk=%08x/%d same=%d\n", mn.x, (int)(mn.d * 1000.0),
           mn.x == mc.x && (int)(mn.d * 1000.0) == (int)(mc.d * 1000.0));
    print_ctr("end", &c1, (long long)f.QuadPart);
    fflush(stdout);
    return 0;
}
