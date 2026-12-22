/* vcrsamp.c - a cross-process sampling profiler for Windows XP: samples one
 * thread of another process (by default its busiest) about 1000 times a
 * second and writes fxprof.c's profile format - and with --stack its RGLSTK1
 * <out>.stk - so scripts/benchmarks/icdprof.py reads it unchanged.
 * Clean-room lane, 2026-12-21. README.md beside this file.
 *
 * WHY: fxprof.c lives in our ICD and sees only titles that load it. UT99,
 * Unreal Gold and Deus Ex (Glide through our g2on3 glide2x), System Shock 2
 * (ddglide) and the D3D titles (the vcr-kmd HAL) had no profiler at all, and
 * UT99 reads 65 fps on .124 against 84 in a period review of the same card.
 *
 * SAFETY, the rules fxprof.c follows, kept across processes:
 * - While the target is suspended the sampler calls only kernel entry points
 *   (GetThreadContext, ReadProcessMemory, QueryPerformanceCounter,
 *   ResumeThread) and writes buffers allocated before sampling began: no
 *   heap, no lock, no console, no file. The target cannot hold a lock this
 *   process needs, and this process takes none while it holds the target.
 * - Stack reads stay inside [ESP, StackBase) with ESP >= StackLimit, both read
 *   from the target's TEB AT THAT SAMPLE: never the guard page below
 *   StackLimit, whose guard a read from another thread would consume, leaving
 *   the target a stack that can no longer grow. A read is bounded by --snap
 *   bytes plus 8 bytes per chain frame (--chain frames at most).
 * - ResumeThread follows SuspendThread on every path. If vcrsamp itself
 *   faults mid-sample the unhandled-exception filter resumes the target; a
 *   console Ctrl+C / close stops the sampler between samples. Only a
 *   TerminateProcess of vcrsamp in the ~50 microseconds a sample holds the
 *   target can leave it suspended - so never force-kill vcrsamp (use the
 *   stop file), and `vcrsamp --resume <tid>` undoes it if it happens.
 *
 * Built with no C runtime: its imports are KERNEL32, PSAPI and WINMM, ntdll's
 * NtQueryInformationThread and advapi32's privilege calls are resolved with
 * GetProcAddress, and the Makefile checks the import table.
 */
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0501
#endif
#define PSAPI_VERSION 1
#include <windows.h>
#include <tlhelp32.h>
#include <psapi.h>
#include <mmsystem.h>
#include "vcrsamp.h"

#define ENTRY __attribute__((force_align_arg_pointer))

/* ---- what gcc may call without being asked (no C runtime) ---------------- */

void *memset(void *d, int c, size_t n);
void *memcpy(void *d, const void *s, size_t n);
void *memmove(void *d, const void *s, size_t n);

void *memset(void *d, int c, size_t n)
{
   unsigned char *p = (unsigned char *) d;
   while (n--)
      *p++ = (unsigned char) c;
   return d;
}

void *memcpy(void *d, const void *s, size_t n)
{
   unsigned char *p = (unsigned char *) d;
   const unsigned char *q = (const unsigned char *) s;
   while (n--)
      *p++ = *q++;
   return d;
}

void *memmove(void *d, const void *s, size_t n)
{
   unsigned char *p = (unsigned char *) d;
   const unsigned char *q = (const unsigned char *) s;
   if (p < q) {
      while (n--)
         *p++ = *q++;
   } else {
      while (n--)
         p[n] = q[n];
   }
   return d;
}

/* ---- state ---------------------------------------------------------------- */

enum { RC_OK = 0, RC_ARGS = 2, RC_FILES = 3, RC_NOPROC = 4, RC_EXITED = 5, RC_ACCESS = 6,
       RC_PICK = 7, RC_TEB = 8, RC_SAMPLE = 9, RC_WRITE = 10, RC_MEM = 11, RC_CLOSE = 12,
       RC_CRASH = 13 };

enum { END_NONE = 0, END_SECS, END_PROCESS, END_THREAD, END_STOPFILE, END_CTRL, END_CLOSE,
       END_ERROR };

static const char *end_name(LONG r)
{
   switch (r) {
   case END_SECS:     return "secs";
   case END_PROCESS:  return "process-exit";
   case END_THREAD:   return "thread-exit";
   case END_STOPFILE: return "stop-file";
   case END_CTRL:     return "ctrl-c";
   case END_CLOSE:    return "console-closed";
   case END_ERROR:    return "error";
   default:           return "none";
   }
}

static vs_args A;
static HANDLE g_stdout = INVALID_HANDLE_VALUE, g_logf = INVALID_HANDLE_VALUE;
static HANDLE g_proc, g_thread, g_sampler;
static DWORD g_pid, g_tid;
static char g_exe[MAX_PATH];
static volatile LONG g_stop;               /* END_*: the first reason wins */
static HANDLE volatile g_susp;             /* the target, while this process holds it suspended */
static uint32_t g_teb;
static int g_low_cpu;                      /* the sampled thread was under 2 % busy (vs_low_cpu) */
static uint64_t g_pick_cpu;                /* its CPU in the window, 100 ns */
static int g_timer;
static LARGE_INTEGER g_qpf, g_qpc0;
static char g_stk_path[MAX_PATH + 16], g_done_path[MAX_PATH + 16], g_stop_path[MAX_PATH + 16];
static char g_cmdbuf[8192];
static char *g_argv[64];
static char g_msgmem[2048];
static char g_info[65536];

/* the sampler's tables, all allocated before sampling begins */
static vs_hist g_hist;
static uint32_t *g_recs;                   /* stack records, rec_dwords each */
static uint32_t g_nrec, g_rec_cap, g_rec_dwords, g_stk_dropped;
static uint8_t g_snapbuf[VS_SNAP_MAX];
static uint32_t g_chain[VS_CHAIN_MAX], g_raw[VS_RAW_MAX];
static vs_mod g_modmem[1024];
static vs_modlist g_mods;
static HMODULE g_hmods[1024];
static unsigned g_mod_refreshes, g_mod_fail, g_mod_trunc;

static struct {
   uint32_t ticks, idle, ctxfail, resumefail;
   uint32_t onstack, nostack, tibfail, copyfail;
   uint32_t walk[VS_WALK_NREASONS], reads;
   uint64_t susp_us, susp_max_us, last_t_us, end_us;
} S;

/* ---- output -------------------------------------------------------------- */

enum { SAY_INFO = 0, SAY_ERROR = 1, SAY_WARN = 2 };

/* to the console (an error or a warning even under --quiet) and to --log */
static void emit(int level, const char *s, size_t n)
{
   DWORD w;
   if (g_stdout != INVALID_HANDLE_VALUE && g_stdout && (level || !A.quiet))
      WriteFile(g_stdout, s, (DWORD) n, &w, NULL);
   if (g_logf != INVALID_HANDLE_VALUE)
      WriteFile(g_logf, s, (DWORD) n, &w, NULL);
}

/* one line, "vcrsamp: ..." - from the main thread only. level: SAY_* (a
 * plain 1 is an error) */
static void say(int level, const char *fmt, ...)
{
   vs_buf b;
   va_list ap;
   vs_buf_init(&b, g_msgmem, sizeof(g_msgmem) - 2);
   vs_puts(&b, level == SAY_ERROR ? "vcrsamp: ERROR: "
               : level == SAY_WARN ? "vcrsamp: WARNING: " : "vcrsamp: ");
   va_start(ap, fmt);
   vs_vfmt(&b, fmt, ap);
   va_end(ap);
   vs_puts(&b, "\r\n");
   emit(level, b.p, b.len);
}

static int path_with(char *dst, size_t cap, const char *base, const char *suffix)
{
   vs_buf b;
   vs_buf_init(&b, dst, cap);
   vs_puts(&b, base);
   vs_puts(&b, suffix);
   return !b.overflow;
}

static int write_parts(const char *path, const void *p1, DWORD n1, const void *p2, DWORD n2,
                       const void *p3, DWORD n3)
{
   HANDLE f = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS,
                          FILE_ATTRIBUTE_NORMAL, NULL);
   DWORD w;
   int ok = 1;
   if (f == INVALID_HANDLE_VALUE)
      return 0;
   if (n1 && (!WriteFile(f, p1, n1, &w, NULL) || w != n1)) ok = 0;
   if (ok && n2 && (!WriteFile(f, p2, n2, &w, NULL) || w != n2)) ok = 0;
   if (ok && n3 && (!WriteFile(f, p3, n3, &w, NULL) || w != n3)) ok = 0;
   if (!CloseHandle(f))
      ok = 0;
   return ok;
}

/* <out>.done, written last on every exit that gets the chance: "rc=N ..." */
static void write_done(int rc, const char *why)
{
   char mem[1024];
   vs_buf b;
   if (!g_done_path[0])
      return;
   vs_buf_init(&b, mem, sizeof(mem));
   vs_fmt(&b, "rc=%d end=%s taken=%u records=%u pid=%u tid=%u%s\r\n%s\r\n", rc,
          end_name(g_stop), g_hist.samples, g_nrec, (unsigned) g_pid, (unsigned) g_tid,
          g_low_cpu ? " warn=low-cpu" : "", why ? why : "");
   write_parts(g_done_path, mem, (DWORD) b.len, NULL, 0, NULL, 0);
}

static int finish(int rc, const char *why)
{
   if (why && *why)
      say(rc != RC_OK, "%s", why);
   write_done(rc, why);
   if (g_timer)
      timeEndPeriod(1);
   g_timer = 0;
   if (g_logf != INVALID_HANDLE_VALUE)
      CloseHandle(g_logf);
   g_logf = INVALID_HANDLE_VALUE;
   return rc;
}

static void set_stop(LONG reason)
{
   InterlockedCompareExchange(&g_stop, reason, END_NONE);
}

static int stop_file_seen(void)
{
   return g_stop_path[0] && GetFileAttributesA(g_stop_path) != INVALID_FILE_ATTRIBUTES;
}

/* ---- time ------------------------------------------------------------------ */

static uint64_t now_us(void)
{
   LARGE_INTEGER t;
   uint64_t d, f = (uint64_t) g_qpf.QuadPart;
   QueryPerformanceCounter(&t);
   d = (uint64_t) (t.QuadPart - g_qpc0.QuadPart);
   return d / f * 1000000u + d % f * 1000000u / f;
}

static uint64_t ft64(FILETIME t)
{
   return (uint64_t) t.dwHighDateTime << 32 | t.dwLowDateTime;
}

/* ---- the safety nets ----------------------------------------------------- */

static char g_crashmem[512];

/* vcrsamp faulted: let the target run again, then die */
static LONG WINAPI ENTRY crash_filter(EXCEPTION_POINTERS *e)
{
   HANDLE h = g_susp;
   vs_buf b;
   if (h)
      ResumeThread(h);
   g_susp = NULL;
   vs_buf_init(&b, g_crashmem, sizeof(g_crashmem));
   vs_fmt(&b, "rc=%d end=crash\r\nvcrsamp faulted (code %08x at %08x); the target was %s\r\n",
          RC_CRASH, (unsigned) e->ExceptionRecord->ExceptionCode,
          (unsigned) (ULONG_PTR) e->ExceptionRecord->ExceptionAddress,
          h ? "suspended and has been resumed" : "not suspended");
   if (g_done_path[0])
      write_parts(g_done_path, b.p, (DWORD) b.len, NULL, 0, NULL, 0);
   emit(1, b.p, b.len);
   return EXCEPTION_EXECUTE_HANDLER;
}

/* Ctrl+C / Ctrl+Break: stop between samples and write the profile as usual.
 * The console closing (or logoff, shutdown): Windows ends this process when
 * the handler returns, so make sure the target is running first. */
static BOOL WINAPI ENTRY ctrl_handler(DWORD type)
{
   if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT) {
      set_stop(END_CTRL);
      return TRUE;
   }
   set_stop(END_CLOSE);
   if (g_sampler)
      WaitForSingleObject(g_sampler, 3000);
   if (g_susp) {
      ResumeThread(g_susp);
      g_susp = NULL;
   }
   return TRUE;
}

/* ---- privileges (advapi32 through GetProcAddress) ------------------------ */

typedef BOOL (WINAPI *opt_t)(HANDLE, DWORD, PHANDLE);
typedef BOOL (WINAPI *lpv_t)(LPCSTR, LPCSTR, PLUID);
typedef BOOL (WINAPI *atp_t)(HANDLE, BOOL, PTOKEN_PRIVILEGES, DWORD, PTOKEN_PRIVILEGES, PDWORD);

static int enable_debug_privilege(void)
{
   HMODULE adv = LoadLibraryA("advapi32.dll");
   opt_t opt;
   lpv_t lpv;
   atp_t atp;
   HANDLE tok;
   TOKEN_PRIVILEGES tp;
   int ok;
   if (!adv)
      return 0;
   opt = (opt_t) (void *) GetProcAddress(adv, "OpenProcessToken");
   lpv = (lpv_t) (void *) GetProcAddress(adv, "LookupPrivilegeValueA");
   atp = (atp_t) (void *) GetProcAddress(adv, "AdjustTokenPrivileges");
   if (!opt || !lpv || !atp)
      return 0;
   if (!opt(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, &tok))
      return 0;
   tp.PrivilegeCount = 1;
   tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED;
   ok = lpv(NULL, "SeDebugPrivilege", &tp.Privileges[0].Luid)
        && atp(tok, FALSE, &tp, sizeof(tp), NULL, NULL) && GetLastError() == ERROR_SUCCESS;
   CloseHandle(tok);
   return ok;
}

/* ---- the process ------------------------------------------------------------ */

static struct { DWORD pid; uint64_t created; } g_pre[256];
static unsigned g_npre;
static vs_inst g_seen_v[256];
static vs_seen g_seen;                  /* --nth: the new instances seen, in order */
static uint32_t g_inst;                 /* --nth: the number of the one sampled */

static uint64_t process_created(DWORD pid)
{
   HANDLE h = OpenProcess(PROCESS_QUERY_INFORMATION, FALSE, pid);
   FILETIME c, e, k, u;
   uint64_t t = 0;
   if (!h)
      return 0;
   if (GetProcessTimes(h, &c, &e, &k, &u))
      t = ft64(c);
   CloseHandle(h);
   return t;
}

static int was_there_before(DWORD pid, uint64_t created)
{
   unsigned i;
   for (i = 0; i < g_npre; i++)
      if (g_pre[i].pid == pid && g_pre[i].created == created)
         return 1;
   return 0;
}

/* one look at the process list. record: note the matches present now (for
 * --new) and match nothing. -> the newest matching pid (with --nth N > 1: the
 * Nth new instance, once it is seen), or 0 */
static DWORD look_for_process(int record, unsigned *nmatch)
{
   HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
   PROCESSENTRY32 pe;
   DWORD best = 0, self = GetCurrentProcessId();
   uint64_t best_created = 0;
   vs_inst look[64];
   uint32_t nlook = 0, i;
   char lookname[MAX_PATH];
   lookname[0] = '\0';
   *nmatch = 0;
   if (s == INVALID_HANDLE_VALUE)
      return 0;
   pe.dwSize = sizeof(pe);
   if (Process32First(s, &pe)) {
      do {
         uint64_t created;
         if (pe.th32ProcessID == self || pe.th32ProcessID == 0)
            continue;
         if (A.pid ? pe.th32ProcessID != A.pid : !vs_name_matches(pe.szExeFile, A.target))
            continue;
         created = process_created(pe.th32ProcessID);
         if (record) {
            if (g_npre < sizeof(g_pre) / sizeof(g_pre[0])) {
               g_pre[g_npre].pid = pe.th32ProcessID;
               g_pre[g_npre].created = created;
               g_npre++;
            }
            continue;
         }
         if (A.newonly && was_there_before(pe.th32ProcessID, created))
            continue;
         (*nmatch)++;
         if (A.nth > 1) {
            if (nlook < sizeof(look) / sizeof(look[0])) {
               look[nlook].pid = pe.th32ProcessID;
               look[nlook].created = created;
               nlook++;
            }
            lstrcpynA(lookname, pe.szExeFile, sizeof(lookname));
            continue;
         }
         if (!best || created > best_created) {
            best = pe.th32ProcessID;
            best_created = created;
            lstrcpynA(g_exe, pe.szExeFile, sizeof(g_exe));
         }
      } while (Process32Next(s, &pe));
   }
   CloseHandle(s);
   if (A.nth > 1) {
      vs_inst_sort(look, nlook);
      for (i = 0; i < nlook && !best; i++) {
         uint32_t before = g_seen.n, k = vs_seen_note(&g_seen, look[i].pid, look[i].created);
         if (k == A.nth) {
            best = look[i].pid;
            g_inst = k;
            lstrcpynA(g_exe, lookname, sizeof(g_exe));
         } else if (g_seen.n > before) {
            say(0, "%s pid %u started: instance %u since vcrsamp did - not sampled, waiting"
                   " for instance %u (--nth)", lookname, (unsigned) look[i].pid, k,
                (unsigned) A.nth);
         }
      }
   }
   return best;
}

static int open_process(void)
{
   DWORD acc = PROCESS_QUERY_INFORMATION | PROCESS_VM_READ | SYNCHRONIZE;
   g_proc = OpenProcess(acc, FALSE, g_pid);
   if (!g_proc && GetLastError() == ERROR_ACCESS_DENIED && enable_debug_privilege()) {
      say(0, "access denied to pid %u; SeDebugPrivilege enabled, trying again", (unsigned) g_pid);
      g_proc = OpenProcess(acc, FALSE, g_pid);
   }
   return g_proc != NULL;
}

/* wait ms for the target, watching for its exit and for a stop -> 0 ok,
 * 1 it exited, 2 stopped */
static int watch(DWORD ms)
{
   DWORD t0 = GetTickCount();
   for (;;) {
      DWORD el = GetTickCount() - t0, slice;
      if (el >= ms)
         return 0;
      slice = ms - el < 100 ? ms - el : 100;
      if (WaitForSingleObject(g_proc, slice) == WAIT_OBJECT_0)
         return 1;
      if (stop_file_seen()) {
         set_stop(END_STOPFILE);
         return 2;
      }
      if (g_stop)
         return 2;
   }
}

/* ---- the thread ---------------------------------------------------------------- */

#define MAXTH 512
static vs_thread g_th[MAXTH];
static unsigned g_nth, g_th_unreadable;

static void snap_threads(int end)
{
   HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
   THREADENTRY32 te;
   if (s == INVALID_HANDLE_VALUE)
      return;
   te.dwSize = sizeof(te);
   if (Thread32First(s, &te)) {
      do {
         HANDLE h;
         FILETIME c, e, k, u;
         uint64_t created, cpu;
         unsigned i;
         if (te.th32OwnerProcessID != g_pid)
            continue;
         h = OpenThread(THREAD_QUERY_INFORMATION, FALSE, te.th32ThreadID);
         if (!h || !GetThreadTimes(h, &c, &e, &k, &u)) {
            if (h)
               CloseHandle(h);
            g_th_unreadable++;
            continue;
         }
         CloseHandle(h);
         created = ft64(c);
         cpu = ft64(k) + ft64(u);
         for (i = 0; i < g_nth; i++)
            if (g_th[i].tid == te.th32ThreadID && g_th[i].created == created)
               break;
         if (i == g_nth) {
            if (g_nth >= MAXTH)
               continue;
            g_th[i].tid = te.th32ThreadID;
            g_th[i].created = created;
            g_th[i].cpu0 = g_th[i].cpu1 = 0;
            g_th[i].have0 = g_th[i].have1 = 0;
            g_nth++;
         }
         if (end) {
            g_th[i].cpu1 = cpu;
            g_th[i].have1 = 1;
         } else {
            g_th[i].cpu0 = cpu;
            g_th[i].have0 = 1;
         }
      } while (Thread32Next(s, &te));
   }
   CloseHandle(s);
}

typedef LONG (WINAPI *ntqit_t)(HANDLE, ULONG, PVOID, ULONG, PULONG);
typedef struct {
   LONG ExitStatus;
   PVOID TebBaseAddress;
   PVOID UniqueProcess, UniqueThread;
   ULONG_PTR AffinityMask;
   LONG Priority, BasePriority;
} vs_tbi;                                   /* THREAD_BASIC_INFORMATION */

static int rpm(uint32_t addr, void *dst, uint32_t len)
{
   SIZE_T got = 0;
   return ReadProcessMemory(g_proc, (LPCVOID) (ULONG_PTR) addr, dst, len, &got) && got == len;
}

static int rpm_cb(void *ctx, uint32_t addr, void *dst, uint32_t len)
{
   (void) ctx;
   return rpm(addr, dst, len);
}

/* the target thread's TEB, checked by its own Self pointer (NT_TIB + 0x18);
 * under WOW64 the 32-bit TEB sits 0x2000 above the one ntdll reports */
static int find_teb(vs_buf *why)
{
   HMODULE nt = GetModuleHandleA("ntdll.dll");
   ntqit_t q = nt ? (ntqit_t) (void *) GetProcAddress(nt, "NtQueryInformationThread") : NULL;
   vs_tbi tbi;
   ULONG len = 0;
   LONG st;
   uint32_t tib[7], teb, k;
   if (!q) {
      vs_puts(why, "ntdll has no NtQueryInformationThread");
      return 0;
   }
   st = q(g_thread, 0 /* ThreadBasicInformation */, &tbi, sizeof(tbi), &len);
   if (st < 0) {
      vs_fmt(why, "NtQueryInformationThread failed, status %08x", (unsigned) st);
      return 0;
   }
   teb = (uint32_t) (ULONG_PTR) tbi.TebBaseAddress;
   for (k = 0; k < 2; k++) {
      uint32_t t = teb + k * 0x2000u;
      if (rpm(t, tib, sizeof(tib)) && tib[6] == t) {
         if (!(tib[1] > tib[2] && tib[1] - tib[2] <= VS_STACK_SPAN_MAX)) {
            vs_fmt(why, "the TEB at %08x names no sane stack (base %08x, limit %08x)", t, tib[1],
                   tib[2]);
            return 0;
         }
         g_teb = t;
         return 1;
      }
   }
   vs_fmt(why, "the TEB the kernel reports (%08x) does not read back as one", teb);
   return 0;
}

/* ---- modules ------------------------------------------------------------------ */

static void refresh_modules(void)
{
   DWORD need = 0, n, i;
   int tries;
   for (tries = 0; tries < 3; tries++) {
      if (EnumProcessModules(g_proc, g_hmods, sizeof(g_hmods), &need))
         break;
      Sleep(5);
   }
   if (tries == 3) {
      g_mod_fail++;
      return;
   }
   g_mod_refreshes++;
   n = need / sizeof(HMODULE);
   if (n > sizeof(g_hmods) / sizeof(g_hmods[0])) {
      n = sizeof(g_hmods) / sizeof(g_hmods[0]);
      g_mod_trunc++;
   }
   for (i = 0; i < n; i++) {
      MODULEINFO mi;
      char path[MAX_PATH];
      if (!GetModuleInformation(g_proc, g_hmods[i], &mi, sizeof(mi)))
         continue;
      path[0] = '\0';
      if (!GetModuleFileNameExA(g_proc, g_hmods[i], path, sizeof(path)))
         path[0] = '\0';
      vs_mod_add(&g_mods, (uint32_t) (ULONG_PTR) mi.lpBaseOfDll, (uint32_t) mi.SizeOfImage, path);
   }
}

/* ---- sampling -------------------------------------------------------------------- */

/* called with the target suspended: ReadProcessMemory into our own buffers,
 * nothing else. -> 1 when the stack was read */
static int stack_copy(const CONTEXT *c, vs_walk_out *w)
{
   uint32_t tib[2], n;
   vs_snap s;
   if (!rpm(g_teb + 4u, tib, 8u)) {          /* StackBase, StackLimit, now */
      S.tibfail++;
      return 0;
   }
   if (!vs_stack_ok(c->Esp, tib[1], tib[0])) {
      S.nostack++;
      return 0;
   }
   n = vs_snap_len(c->Esp, tib[0], A.snap);
   if (n && !rpm(c->Esp, g_snapbuf, n)) {
      S.copyfail++;
      return 0;
   }
   s.base = c->Esp;
   s.len = n;
   s.buf = g_snapbuf;
   vs_walk(c->Esp, c->Ebp, tib[0], &s, rpm_cb, NULL, g_chain, A.chain, g_raw, A.raw, w);
   return 1;
}

enum { SAMPLE_OK, SAMPLE_FAIL, SAMPLE_GONE };

static int take_sample(uint64_t t_us)
{
   CONTEXT c;
   vs_walk_out w;
   uint64_t a, b;
   int ok, onstack = 0;
   unsigned i;
   a = now_us();
   if (SuspendThread(g_thread) == (DWORD) -1)
      return SAMPLE_GONE;
   g_susp = g_thread;
   /* ---- the target is stopped: kernel calls and our own buffers only ---- */
   c.ContextFlags = CONTEXT_CONTROL | CONTEXT_INTEGER;
   ok = GetThreadContext(g_thread, &c);
   if (ok && A.stack)
      onstack = stack_copy(&c, &w);
   if (ResumeThread(g_thread) == (DWORD) -1)
      S.resumefail++;
   g_susp = NULL;
   /* ---- the target runs again ---- */
   b = now_us();
   S.susp_us += b - a;
   if (b - a > S.susp_max_us)
      S.susp_max_us = b - a;
   if (!ok) {
      S.ctxfail++;
      S.idle++;
      return SAMPLE_FAIL;
   }
   S.last_t_us = t_us;
   vs_hist_add(&g_hist, c.Eip);
   if (!A.stack)
      return SAMPLE_OK;
   if (onstack) {
      S.onstack++;
      S.walk[w.stop]++;
      S.reads += w.reads;
   } else {
      for (i = 0; i < A.chain; i++)
         g_chain[i] = 0;
      for (i = 0; i < A.raw; i++)
         g_raw[i] = 0;
   }
   if (g_nrec < g_rec_cap) {
      vs_stk_pack(g_recs + (size_t) g_nrec * g_rec_dwords, vs_bucket_of(t_us, A.bucket_ms),
                  c.Eip, c.Esp, c.Ebp, g_chain, A.chain, g_raw, A.raw);
      g_nrec++;
   } else {
      g_stk_dropped++;
   }
   return SAMPLE_OK;
}

/* The tick: winmm's periodic timer setting an auto-reset event. Measured in
 * the XP build VM (2026-12-21): Sleep(1) under timeBeginPeriod(1) sleeps two
 * ticks on XP - 511 samples a second at --hz 1000. The timer keeps the rate
 * the clock allows, and a late tick is one wake, never a burst of catch-up
 * samples. No busy-wait: .124 has one CPU, and it is the game's. Sleep is the
 * fallback when the timer cannot be had (g_timer_kind says which ran). */
static const char *g_timer_kind = "none";
static uint32_t g_tick_timeouts;

static DWORD WINAPI ENTRY sampler_main(LPVOID unused)
{
   uint64_t end_us = (uint64_t) A.secs * 1000000u;
   UINT period = A.hz >= 1000u ? 1u : 1000u / A.hz;
   HANDLE tick = CreateEventA(NULL, FALSE, FALSE, NULL);
   MMRESULT mm = tick ? timeSetEvent(period, 0, (LPTIMECALLBACK) tick, 0,
                                     TIME_PERIODIC | TIME_CALLBACK_EVENT_SET) : 0;
   (void) unused;
   g_timer_kind = mm ? "mm" : "sleep";
   for (;;) {
      uint64_t t;
      if (g_stop)
         break;
      if (mm) {
         if (WaitForSingleObject(tick, 1000) == WAIT_TIMEOUT)
            g_tick_timeouts++;              /* no tick for a second: look at g_stop, wait again */
      } else {
         Sleep(period);
      }
      if (g_stop)
         break;
      t = now_us();
      if (t >= end_us) {
         set_stop(END_SECS);
         break;
      }
      S.ticks++;
      if (take_sample(t) == SAMPLE_GONE) {
         set_stop(END_THREAD);
         break;
      }
   }
   S.end_us = now_us();
   if (mm)
      timeKillEvent(mm);
   if (tick)
      CloseHandle(tick);
   return 0;
}

/* ---- writing ------------------------------------------------------------------ */

static void *big_alloc(size_t n)
{
   return VirtualAlloc(NULL, n, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
}

static void info_header(vs_buf *ib, const char *pick, unsigned picked)
{
   unsigned i, shown = 0;
   uint64_t first = (uint64_t) -1;
   vs_fmt(ib, "# vcrsamp v" VS_VERSION " target=");
   vs_put_word(ib, A.target);
   vs_puts(ib, " matched=");
   vs_put_word(ib, g_exe);
   vs_fmt(ib, " pid=%u tid=%u pick=%s pick_ms=%u pick_cpu_ms=%U low_cpu=%u threads=%u"
              " unreadable=%u hz=%u secs=%u wait_s=%u delay_s=%u stack=%u chain=%u raw=%u"
              " snap=%u bucket_ms=%u new=%u nth=%u instance=%u instances_seen=%u\n",
          (unsigned) g_pid, (unsigned) g_tid, pick, A.pick_ms, g_pick_cpu / 10000u,
          (unsigned) g_low_cpu, g_nth, g_th_unreadable, A.hz, A.secs, A.wait_s, A.delay_s,
          (unsigned) A.stack, A.chain, A.raw, A.snap, A.bucket_ms, (unsigned) A.newonly,
          (unsigned) A.nth, A.nth > 1 ? g_inst : 0u, g_seen.n);
   for (i = 0; i < g_nth; i++)
      if (g_th[i].created < first)
         first = g_th[i].created;
   for (i = 0; i < g_nth && shown < 200; i++, shown++) {
      uint64_t d = vs_thread_delta(&g_th[i]);
      vs_fmt(ib, "# vcrsamp thread %u cpu_ms=%U created_ms=%U%s%s\n", g_th[i].tid, d / 10000u,
             (g_th[i].created - first) / 10000u, g_th[i].have1 ? "" : " gone",
             i == picked ? " picked" : "");
   }
   if (g_nth > shown)
      vs_fmt(ib, "# vcrsamp threads not listed: %u\n", g_nth - shown);
}

static int write_outputs(LONG reason, int *refused)
{
   uint64_t wall_us = S.end_us > S.last_t_us ? S.end_us : S.last_t_us + 1u;
   uint32_t nfr = 0, *durs = NULL, nrows, clamped = 0;
   vs_row *rows;
   char *text;
   size_t cap;
   vs_buf tb, ib;
   vs_prof_info in;
   vs_stk_info st;
   FILETIME c, e, k, u;
   uint64_t sampler_cpu = 0;
   uint32_t taken = g_hist.samples;
   int ok = 1;

   if (!S.ticks)
      wall_us = S.end_us;
   /* a run that ran its --secs is exactly --secs long: the sampler notices the
    * deadline up to a Sleep late, and that sliver would be a frame of its own
    * with no samples (measured under Wine: a 0.6 ms 9th frame of an 8 s run).
    * Every sample was taken before the deadline, so none moves. */
   if (reason == END_SECS && wall_us > (uint64_t) A.secs * 1000000u)
      wall_us = (uint64_t) A.secs * 1000000u;
   if (g_sampler && GetThreadTimes(g_sampler, &c, &e, &k, &u))
      sampler_cpu = ft64(k) + ft64(u);
   /* the frames: wall-clock slices */
   if (A.stack) {
      nfr = vs_bucket_count(wall_us, A.bucket_ms);
      durs = (uint32_t *) big_alloc((size_t) (nfr ? nfr : 1) * 4u);
      if (!durs)
         return 0;
      vs_bucket_durs(durs, nfr, wall_us, A.bucket_ms);
      clamped = vs_frames_clamp(g_recs, g_nrec, g_rec_dwords, nfr);
   }
   rows = (vs_row *) big_alloc(((size_t) 1u << VS_HIST_LOG2) * sizeof(vs_row));
   if (!rows)
      return 0;
   nrows = vs_hist_rows(&g_hist, rows, 1u << VS_HIST_LOG2);

   /* the info block: how the run went, none of it readable as the header */
   vs_buf_init(&ib, g_info + vs_strlen(g_info), sizeof(g_info) - vs_strlen(g_info));
   vs_fmt(&ib, "# vcrsamp end=%s ticks=%u taken=%u idle=%u ctx_fail=%u resume_fail=%u wall_ms=%U"
               " rate_hz=%U timer=%s tick_timeouts=%u suspended_us_mean=%U suspended_us_max=%U"
               " suspended_ms_total=%U sampler_cpu_ms=%U\n",
          end_name(reason), S.ticks, taken, S.idle, S.ctxfail, S.resumefail, wall_us / 1000u,
          wall_us ? (uint64_t) taken * 1000000u / wall_us : 0, g_timer_kind, g_tick_timeouts,
          taken ? S.susp_us / taken : 0, S.susp_max_us, S.susp_us / 1000u, sampler_cpu / 10000u);
   if (A.stack)
      vs_fmt(&ib, "# vcrsamp stack on_stack=%u not_on_stack=%u tib_fail=%u copy_fail=%u"
                  " chain_depth=%u chain_off_stack=%u chain_down=%u chain_read_fail=%u"
                  " reads_past_copy=%u frames=%u records=%u records_dropped=%u records_folded=%u\n",
             S.onstack, S.nostack, S.tibfail, S.copyfail, S.walk[VS_WALK_DEPTH],
             S.walk[VS_WALK_OUT], S.walk[VS_WALK_DOWN], S.walk[VS_WALK_READ], S.reads, nfr,
             g_nrec, g_stk_dropped, clamped);
   vs_fmt(&ib, "# vcrsamp modules=%u refreshes=%u refresh_fail=%u truncated=%u conflicts=%u"
               " no_room=%u\n", g_mods.n, g_mod_refreshes, g_mod_fail, g_mod_trunc,
          g_mods.conflicts, g_mods.full);
   if (A.stack)
      vs_fmt(&ib, "# vcrsamp frames: one .stk frame is %u ms of wall time from the start of"
                  " sampling (the last one partial); icdprof's fps line counts those slices,"
                  " not the game's frames\n", A.bucket_ms);

   cap = 4096u + vs_strlen(g_info) + ((size_t) nrows + 1u) * (31u + VS_PATH_MAX)
         + (size_t) g_mods.n * (25u + VS_PATH_MAX) + 2u * MAX_PATH;
   text = (char *) big_alloc(cap);
   if (!text)
      return 0;
   vs_buf_init(&tb, text, cap);
   in.idle = S.idle;
   in.pid = g_pid;
   in.tid = g_tid;
   in.exe = g_exe;
   in.pick = A.thread_mode == VS_T_BUSIEST ? "busiest" : A.thread_mode == VS_T_FIRST ? "first" : "tid";
   in.end = end_name(reason);
   in.hz = A.hz;
   in.bucket_ms = A.bucket_ms;
   in.ticks = S.ticks;
   in.wall_ms = (uint32_t) (wall_us / 1000u);
   st.on = A.stack;
   st.path = g_stk_path;
   st.records = g_nrec;
   st.frames = nfr;
   st.dropped = g_stk_dropped;
   st.chain = A.chain;
   st.raw = A.raw;
   *refused = vs_write_profile(&tb, &in, &g_hist, rows, nrows, &g_mods, g_info, &st);
   if (tb.overflow) {
      say(1, "the profile text did not fit its buffer (%U bytes)", (uint64_t) cap);
      return 0;
   }
   if (A.stack) {
      uint8_t h[40];
      vs_stk_header(h, g_nrec, nfr, A.chain, A.raw, g_stk_dropped);
      if (!write_parts(g_stk_path, h, 40, durs, nfr * 4u, g_recs,
                       (DWORD) ((size_t) g_nrec * g_rec_dwords * 4u))) {
         say(1, "cannot write %s (error %u)", g_stk_path, (unsigned) GetLastError());
         ok = 0;
      }
   }
   if (!write_parts(A.out, text, (DWORD) tb.len, NULL, 0, NULL, 0)) {
      say(1, "cannot write %s (error %u)", A.out, (unsigned) GetLastError());
      ok = 0;
   }
   if (ok)
      say(0, "wrote %s: %u samples, %u addresses, %u modules%s", A.out, taken, nrows, g_mods.n,
          A.stack ? "; stack records -> .stk" : "");
   return ok;
}

/* ---- the program ----------------------------------------------------------------- */

static int do_resume(uint32_t tid)
{
   HANDLE h = OpenThread(THREAD_SUSPEND_RESUME | THREAD_QUERY_INFORMATION, FALSE, tid);
   DWORD prev;
   if (!h) {
      say(1, "cannot open thread %u (error %u)", tid, (unsigned) GetLastError());
      return RC_ACCESS;
   }
   prev = ResumeThread(h);
   CloseHandle(h);
   if (prev == (DWORD) -1) {
      say(1, "ResumeThread(%u) failed (error %u)", tid, (unsigned) GetLastError());
      return RC_ACCESS;
   }
   if (prev == 0)
      say(0, "thread %u was not suspended - nothing to undo", tid);
   else
      say(0, "thread %u resumed once: its suspend count was %u, now %u", tid, (unsigned) prev,
          (unsigned) prev - 1u);
   return RC_OK;
}

static int vcrsamp_main(void)
{
   char err[256], whymem[512];
   vs_buf why;
   int argc, rc, refused = 0;
   unsigned nmatch = 0, picked = 0, i;
   DWORD t0;
   LONG reason;
   int pr;
   const char *pickname;

   g_stdout = GetStdHandle(STD_OUTPUT_HANDLE);
   argc = vs_split_cmdline(GetCommandLineA(), g_cmdbuf, sizeof(g_cmdbuf), g_argv,
                           (int) (sizeof(g_argv) / sizeof(g_argv[0])));
   if (argc < 0) {
      say(1, "the command line is too long");
      return RC_ARGS;
   }
   if (vs_parse_args(argc, g_argv, &A, err, sizeof(err))) {
      emit(1, vs_usage(), vs_strlen(vs_usage()));
      say(1, "%s", err);
      return RC_ARGS;
   }
   if (A.help) {
      emit(0, vs_usage(), vs_strlen(vs_usage()));
      return RC_OK;
   }
   if (!A.resume_tid
       && (!path_with(g_stk_path, sizeof(g_stk_path), A.out, ".stk")
           || !path_with(g_done_path, sizeof(g_done_path), A.out, ".done")
           || !path_with(g_stop_path, sizeof(g_stop_path), A.stopfile ? A.stopfile : A.out,
                         A.stopfile ? "" : ".stop"))) {
      g_done_path[0] = '\0';
      say(1, "the output path is too long");
      return RC_ARGS;
   }
   if (g_done_path[0])
      DeleteFileA(g_done_path);             /* a .done from an earlier run says nothing now */
   if (A.log) {
      g_logf = CreateFileA(A.log, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, NULL);
      if (g_logf == INVALID_HANDLE_VALUE) {
         char m[MAX_PATH + 64];
         vs_buf mb;
         vs_buf_init(&mb, m, sizeof(m));
         vs_fmt(&mb, "cannot create the log %s (error %u)", A.log, (unsigned) GetLastError());
         return finish(RC_FILES, m);
      }
   }
   if (A.resume_tid)
      return finish(do_resume(A.resume_tid), NULL);
   if (stop_file_seen())
      return finish(RC_ARGS, "the stop file is there before the start - delete it first");
   SetUnhandledExceptionFilter(crash_filter);
   SetConsoleCtrlHandler(ctrl_handler, TRUE);
   if (!QueryPerformanceFrequency(&g_qpf) || g_qpf.QuadPart <= 0)
      return finish(RC_SAMPLE, "no performance counter");
   g_timer = timeBeginPeriod(1) == TIMERR_NOERROR;
   if (!g_timer)
      say(0, "timeBeginPeriod(1) failed: Sleep(1) may sleep a whole scheduler tick");

   /* ---- the process ---- */
   vs_buf_init(&why, whymem, sizeof(whymem));
   if (A.pid && A.pid == GetCurrentProcessId())
      return finish(RC_ARGS, "the target is vcrsamp itself");
   vs_seen_init(&g_seen, g_seen_v, sizeof(g_seen_v) / sizeof(g_seen_v[0]));
   if (A.newonly && !A.pid)
      look_for_process(1, &nmatch);
   t0 = GetTickCount();
   for (;;) {
      g_pid = look_for_process(0, &nmatch);
      if (g_pid)
         break;
      if (stop_file_seen() || g_stop) {
         set_stop(END_STOPFILE);
         return finish(RC_NOPROC, "stopped while waiting for the process");
      }
      if (GetTickCount() - t0 >= A.wait_s * 1000u) {
         vs_fmt(&why, "no process %s%s%s%s (waited %u s)", A.pid ? "with pid " : "named ",
                A.target, A.newonly ? " started after vcrsamp" : "",
                A.newonly && g_npre ? " - one that was already running is ignored (--new)" : "",
                A.wait_s);
         if (A.nth > 1)
            vs_fmt(&why, "; saw %u of the %u instances --nth asks for%s", g_seen.n,
                   (unsigned) A.nth, g_seen.lost ? " (and lost count of some)" : "");
         return finish(RC_NOPROC, why.p);
      }
      Sleep(250);
   }
   if (nmatch > 1 && A.nth == 1)
      say(0, "%u processes match %s: the newest, pid %u, is the target", nmatch, A.target,
          (unsigned) g_pid);
   if (!open_process()) {
      vs_fmt(&why, "cannot open pid %u (error %u)", (unsigned) g_pid, (unsigned) GetLastError());
      return finish(RC_ACCESS, why.p);
   }
   say(0, "target %s pid %u", g_exe, (unsigned) g_pid);
   if (A.delay_s) {
      pr = watch(A.delay_s * 1000u);
      if (pr == 1)
         return finish(RC_EXITED, "the process exited during --delay: nothing to sample");
      if (pr == 2)
         return finish(RC_SAMPLE, "stopped during --delay, before sampling began");
   }

   /* ---- the thread ---- */
   snap_threads(0);
   pr = watch(A.pick_ms);
   if (pr == 1)
      return finish(RC_EXITED, "the process exited while its threads were timed");
   if (pr == 2)
      return finish(RC_SAMPLE, "stopped while the threads were timed, before sampling began");
   snap_threads(1);
   pickname = A.thread_mode == VS_T_BUSIEST ? "busiest" : A.thread_mode == VS_T_FIRST ? "first" : "tid";
   rc = vs_pick_thread(g_th, g_nth, A.thread_mode, A.tid, &picked);
   if (rc != VS_PICK_OK) {
      if (rc == VS_PICK_NONE)
         vs_fmt(&why, "pid %u shows no thread whose times can be read (%u unreadable)",
                (unsigned) g_pid, g_th_unreadable);
      else if (rc == VS_PICK_NOTID)
         vs_fmt(&why, "pid %u has no thread %u", (unsigned) g_pid, A.tid);
      else
         vs_fmt(&why, "no thread of pid %u used any CPU in the %u ms window - nothing to profile"
                      " (--thread first samples the first thread anyway)", (unsigned) g_pid,
                A.pick_ms);
      for (i = 0; i < g_nth; i++)
         say(1, "  thread %u cpu %U ms", g_th[i].tid, vs_thread_delta(&g_th[i]) / 10000u);
      return finish(RC_PICK, why.p);
   }
   g_tid = g_th[picked].tid;
   g_pick_cpu = vs_thread_delta(&g_th[picked]);
   g_low_cpu = vs_low_cpu(g_pick_cpu, A.pick_ms);
   for (i = 0; i < g_nth; i++)
      say(0, "  thread %u: %U ms CPU in %u ms%s", g_th[i].tid, vs_thread_delta(&g_th[i]) / 10000u,
          A.pick_ms, i == picked ? "  <- sampled" : "");
   if (g_low_cpu)
      say(SAY_WARN, A.thread_mode == VS_T_BUSIEST
                    ? "the busiest thread, %u, used %U ms of CPU in %u ms (under 2 %%): the"
                      " process looks idle - a dialog, a minimised window, a load still running,"
                      " the wrong process? Sampled anyway; the profile says where it waits"
                    : "thread %u used %U ms of CPU in %u ms (under 2 %%): the samples will"
                      " mostly show where it waits",
          (unsigned) g_tid, g_pick_cpu / 10000u, A.pick_ms);
   g_thread = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION,
                         FALSE, g_tid);
   if (!g_thread && GetLastError() == ERROR_ACCESS_DENIED && enable_debug_privilege())
      g_thread = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_QUERY_INFORMATION,
                            FALSE, g_tid);
   if (!g_thread) {
      vs_fmt(&why, "cannot open thread %u (error %u)", (unsigned) g_tid, (unsigned) GetLastError());
      return finish(RC_ACCESS, why.p);
   }
   if (A.stack && !find_teb(&why))
      return finish(RC_TEB, why.p);

   /* ---- the tables, before the first sample ---- */
   {
      uint32_t *e = (uint32_t *) big_alloc(((size_t) 2u << VS_HIST_LOG2) * 4u);
      if (!e)
         return finish(RC_MEM, "no memory for the histogram");
      vs_hist_init(&g_hist, e, e + (1u << VS_HIST_LOG2), VS_HIST_LOG2);
   }
   if (A.stack) {
      uint64_t want = (uint64_t) A.secs * A.hz + (uint64_t) A.secs * A.hz / 8u + 4096u;
      g_rec_dwords = vs_rec_dwords(A.chain, A.raw);
      if (want * g_rec_dwords * 4u > VS_STK_BYTES_MAX)
         want = VS_STK_BYTES_MAX / (g_rec_dwords * 4u);
      g_rec_cap = (uint32_t) want;
      g_recs = (uint32_t *) big_alloc((size_t) g_rec_cap * g_rec_dwords * 4u);
      if (!g_recs)
         return finish(RC_MEM, "no memory for the stack records");
   }
   vs_mods_init(&g_mods, g_modmem, sizeof(g_modmem) / sizeof(g_modmem[0]));
   refresh_modules();
   {
      vs_buf ib;
      vs_buf_init(&ib, g_info, sizeof(g_info));
      info_header(&ib, pickname, picked);
   }
   say(0, "sampling thread %u of %s (pid %u) at about %u Hz for %u s%s -> %s", (unsigned) g_tid,
       g_exe, (unsigned) g_pid, A.hz, A.secs, A.stack ? " with stacks" : "", A.out);

   /* ---- sample ---- */
   QueryPerformanceCounter(&g_qpc0);
   g_sampler = CreateThread(NULL, 0, sampler_main, NULL, CREATE_SUSPENDED, NULL);
   if (!g_sampler)
      return finish(RC_SAMPLE, "cannot start the sampler thread");
   SetThreadPriority(g_sampler, THREAD_PRIORITY_TIME_CRITICAL);
   ResumeThread(g_sampler);
   for (i = 1;; i++) {
      HANDLE hs[2];
      DWORD r;
      hs[0] = g_sampler;
      hs[1] = g_proc;
      r = WaitForMultipleObjects(2, hs, FALSE, 100);
      if (r == WAIT_OBJECT_0)
         break;
      if (r == WAIT_OBJECT_0 + 1)
         set_stop(END_PROCESS);
      else if (r == WAIT_FAILED)
         set_stop(END_ERROR);
      else if (stop_file_seen())
         set_stop(END_STOPFILE);
      if (g_stop) {
         if (WaitForSingleObject(g_sampler, 10000) != WAIT_OBJECT_0) {
            HANDLE h = g_susp;
            if (h)
               ResumeThread(h);
            return finish(RC_SAMPLE, h ? "the sampler did not stop in 10 s; the target was"
                                         " resumed from the main thread"
                                       : "the sampler did not stop in 10 s");
         }
         break;
      }
      if (i % 20 == 0)
         refresh_modules();                 /* every ~2 s: a DLL that comes and goes */
   }
   reason = g_stop;
   /* the thread went with its process? On XP the thread is gone before the
    * process object is signalled (measured: an exiting target read
    * thread-exit with a zero wait), so give the process 2 s to finish */
   if (WaitForSingleObject(g_proc, reason == END_THREAD ? 2000 : 0) == WAIT_OBJECT_0)
      reason = END_PROCESS;
   else
      refresh_modules();
   g_stop = reason;                         /* <out>.done says what the profile says */
   if (reason == END_THREAD)
      say(0, "thread %u exited; sampling ended there", (unsigned) g_tid);

   /* ---- write ---- */
   if (!write_outputs(reason, &refused))
      return finish(RC_WRITE, "the profile was not written whole");
   if (refused)
      say(1, "the info block was refused by the writer (a bug): left out of the profile");
   if (S.resumefail)
      return finish(RC_SAMPLE, "ResumeThread failed during sampling - check the target");
   if (!g_hist.samples) {
      vs_fmt(&why, "no sample was taken (%u ticks, %u context reads failed, end=%s)", S.ticks,
             S.ctxfail, end_name(reason));
      return finish(RC_SAMPLE, why.p);
   }
   if (reason == END_CLOSE)
      return finish(RC_CLOSE, "the console closed: the profile holds what was sampled");
   if (reason == END_ERROR)
      return finish(RC_SAMPLE, "a wait failed while sampling: the profile holds what was sampled");
   vs_fmt(&why, "done: end=%s, %u samples in %U ms", end_name(reason), g_hist.samples,
          S.end_us / 1000u);
   return finish(RC_OK, why.p);
}

void ENTRY vs_entry(void);
void ENTRY vs_entry(void)
{
   ExitProcess((UINT) vcrsamp_main());
}
