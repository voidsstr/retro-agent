/* fxprof.c - [retro3dfx] 0.1.67: an opt-in sampling profiler for the render
 * thread, because XP ships none and the Voodoo 5 6000 is CPU-bound.
 *
 * WHY: with four VSA-100s Quake II runs at the same ~215 fps at 640x480 and at
 * 320x240 on one chip - the card is waiting on the CPU. Which part of the
 * CPU (our Mesa T&L, the fx vertex emit, Glide's triangle setup, the game
 * itself) cannot be read off a frame rate, and guessing at it is how an
 * optimisation pass spends a day on the wrong function.
 *
 * HOW: RETROGL_PROF=<output path> in the game's environment. At the first
 * wglMakeCurrent the calling thread - the one that renders - becomes the
 * target, and a TIME_CRITICAL sampler thread suspends it every ~1 ms, reads
 * its EIP and resumes it. A sample counts only while wglSwapBuffers has run
 * in the last 100 ms, so level loading and menus stay out of the profile. At
 * process exit (cleangraphics, the atexit handler) the histogram is written
 * as "eip count allocation-base module-path" lines; our DLLs keep their
 * symbols, so scripts/benchmarks/icdprof.py names the functions on the host.
 *
 * SAFETY: while the target is suspended the sampler calls ONLY kernel entry
 * points (SuspendThread, GetThreadContext, ResumeThread, Sleep) and writes a
 * static table - no heap, no CRT, no loader lock - so it can never wait on a
 * lock the suspended thread holds. winmm's timeBeginPeriod is resolved with
 * LoadLibrary so the ICD gains no static import. Unset, none of this runs:
 * fxProfStart returns on the getenv and fxProfFrame is one store.
 */

#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include "fxrlog.h"

#define PROF_SLOTS   65536u        /* power of two; open addressing */
#define PROF_PROBES  64

static DWORD prof_eip[PROF_SLOTS];
static DWORD prof_cnt[PROF_SLOTS];
static volatile LONG prof_run;
static volatile DWORD prof_lastswap;
static DWORD prof_samples, prof_idle, prof_dropped;

/* [retro3dfx 0.1.101 candidate] RETROGL_PROF_FRAME=<ms> (1-1000): keep a
 * frame's samples only when that frame, swap to swap, took at most <ms>. The
 * 100 ms rule below counts a loading screen as busy, because it swaps every
 * few tens of milliseconds while the engine reads its files: RtCW's
 * "demo-only" profile held 4280 busy samples, about 8.5 s, for a 4.2 s demo,
 * and its 6.7 % in ntdll was most likely that file I/O (a thread in a
 * system call samples at ntdll's KiFastSystemCallRet) - retro-agent
 * vcr-kmd/evidence/perf_1219/rtcw. The sampler holds a frame's samples
 * until the render thread's next swap says how long the frame took. */
#define PROF_PEND 2048u            /* samples held for one frame */
#define PROF_DURS 1024u            /* frame lengths kept, by swap count */
static DWORD prof_frame_ms;        /* 0 = the 100 ms rule */
static volatile LONG prof_seq;     /* swaps so far */
static volatile DWORD prof_dur[PROF_DURS];   /* ms, by (swap count & mask) */
static LARGE_INTEGER prof_qpf, prof_prev;
static DWORD prof_pend[PROF_PEND];
static DWORD prof_frames_kept, prof_frames_long;
static HANDLE prof_target, prof_thread;
static char prof_path[MAX_PATH];

/* [retro3dfx 0.1.100-stkprof candidate] RETROGL_PROF_STACK=1: keep, with
 * every sample, where it was called from - and every frame's length - in a
 * second file, <RETROGL_PROF>.stk. A flat profile names the function a
 * sample landed in and nothing else: a thread inside a system call samples
 * at ntdll's KiFastSystemCallRet, which names neither the call nor who made
 * it, and an ntdll heap walk names neither the allocation nor its caller
 * (Serious Sam TSE: 5.7 % and 1.4 % of its render thread, perf_1220/tse_prof).
 * A record holds the frame (swaps so far), EIP, ESP, EBP, the EBP chain's
 * return addresses (PROF_CHAIN deep: ntdll, kernel32 and msvcrt keep frame
 * pointers) and the first PROF_RAW words at ESP (our DLLs and most games are
 * built without frame pointers, so the host finds their return addresses in
 * these by the CALL before each). The host chooses the frames afterwards -
 * the last N, or those under a length - so a loading screen that swaps
 * every few tens of milliseconds can be left out exactly.
 * SAFETY: while the target is suspended the sampler only reads the target's
 * own committed stack, [StackLimit, StackBase) as its TEB says AT THAT
 * SAMPLE, and writes a buffer allocated before sampling began. No call, no
 * lock, no heap - and never the guard page below StackLimit: a read of it
 * from this thread would take the guard away from the render thread, whose
 * stack could then no longer grow. */
#define PROF_CHAIN 4
#define PROF_RAW   12
typedef struct {
   DWORD frame, eip, esp, ebp;
   DWORD chain[PROF_CHAIN];
   DWORD raw[PROF_RAW];
} prof_rec;
#define PROF_STK_RECS   300000u    /* 24 MB at most, committed on first touch */
#define PROF_STK_FRAMES 262144u
static prof_rec *prof_stk;         /* NULL = no stacks */
static DWORD prof_stk_n, prof_stk_dropped;
static DWORD *prof_fdur;           /* microseconds, by frame number */
static volatile NT_TIB *prof_tib;  /* the render thread's TEB */

static __inline int
stk_in(DWORD a, DWORD lo, DWORD hi)
{
   return !(a & 3) && a >= lo && a < hi && hi - a >= 4;
}

/* called with the target suspended; c holds its EIP, ESP and EBP */
static void
stk_record(const CONTEXT *c)
{
   prof_rec *r;
   DWORD lo, hi, fp, i;
   if (!prof_stk)
      return;
   if (prof_stk_n >= PROF_STK_RECS) { prof_stk_dropped++; return; }
   r = &prof_stk[prof_stk_n++];
   r->frame = (DWORD) prof_seq;
   r->eip = c->Eip; r->esp = c->Esp; r->ebp = c->Ebp;
   for (i = 0; i < PROF_CHAIN; i++) r->chain[i] = 0;
   for (i = 0; i < PROF_RAW; i++)   r->raw[i] = 0;
   lo = (DWORD) prof_tib->StackLimit;
   hi = (DWORD) prof_tib->StackBase;
   if (hi <= lo || hi - lo > 0x4000000u || c->Esp < lo || c->Esp >= hi)
      return;                         /* not on its own stack (a fiber?): EIP only */
   lo = c->Esp;                       /* below ESP is no live frame */
   for (i = 0; i < PROF_RAW && stk_in(lo + 4 * i, lo, hi); i++)
      r->raw[i] = *(const volatile DWORD *) (lo + 4 * i);
   fp = c->Ebp;
   for (i = 0; i < PROF_CHAIN && stk_in(fp, lo, hi) && stk_in(fp + 4, lo, hi); i++) {
      DWORD next = *(const volatile DWORD *) fp;
      r->chain[i] = *(const volatile DWORD *) (fp + 4);
      if (next <= fp)
         break;                       /* frames go UP the stack */
      fp = next;
   }
}

static void
prof_add(DWORD eip)
{
   DWORD h = (eip * 2654435761u) >> 16, i;
   for (i = 0; i < PROF_PROBES; i++) {
      DWORD k = (h + i) & (PROF_SLOTS - 1);
      if (prof_eip[k] == eip) { prof_cnt[k]++; return; }
      if (prof_eip[k] == 0)   { prof_eip[k] = eip; prof_cnt[k] = 1; return; }
   }
   prof_dropped++;
}

static DWORD WINAPI
prof_main(LPVOID unused)
{
   CONTEXT c;
   (void) unused;
   LONG cur = prof_seq;               /* the frame the held samples belong to */
   DWORD npend = 0;
   int over = 0;                      /* that frame outgrew the hold: it is long */
   while (prof_run) {
      Sleep(1);
      if (prof_frame_ms) {
         LONG s = prof_seq;
         if (s != cur) {
            /* frame `cur` ended at the swap that made it cur + 1 */
            if (!over && (DWORD) (s - cur) <= PROF_DURS
                && prof_dur[(DWORD) cur & (PROF_DURS - 1)] <= prof_frame_ms) {
               DWORD i;
               for (i = 0; i < npend; i++)
                  prof_add(prof_pend[i]);
               prof_samples += npend;
               prof_frames_kept++;
            } else {
               prof_idle += npend;
               prof_frames_long++;
            }
            npend = 0;
            over = 0;
            cur = s;
         }
         if (over || npend >= PROF_PEND) { over = 1; prof_idle++; continue; }
         if (SuspendThread(prof_target) == (DWORD) -1)
            break;
         c.ContextFlags = CONTEXT_CONTROL;
         if (GetThreadContext(prof_target, &c)) {
            prof_pend[npend++] = c.Eip;
            stk_record(&c);
         }
         ResumeThread(prof_target);
         continue;
      }
      if (GetTickCount() - prof_lastswap > 100) { prof_idle++; continue; }
      if (SuspendThread(prof_target) == (DWORD) -1)
         break;                       /* the thread is gone */
      c.ContextFlags = CONTEXT_CONTROL;
      if (GetThreadContext(prof_target, &c)) {
         prof_add(c.Eip);
         prof_samples++;
         stk_record(&c);
      }
      ResumeThread(prof_target);
   }
   prof_idle += npend;                /* the last frame never ended */
   return 0;
}

/* "# mod <base> <SizeOfImage> <path>" for every image mapped now: a return
 * address can sit in a module no EIP sample landed in. */
static void
stk_modules(FILE *f)
{
   MEMORY_BASIC_INFORMATION mbi;
   DWORD a = 0x10000u, last = 0;
   while (a < 0x80000000u && VirtualQuery((LPCVOID) a, &mbi, sizeof(mbi)) == sizeof(mbi)) {
      DWORD base = (DWORD) mbi.AllocationBase, next;
      if (mbi.Type == MEM_IMAGE && base && base != last && base == (DWORD) mbi.BaseAddress
          && mbi.State == MEM_COMMIT && !(mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD))) {
         char mod[MAX_PATH];
         DWORD size = 0;
         const IMAGE_DOS_HEADER *d = (const IMAGE_DOS_HEADER *) base;
         if (d->e_magic == IMAGE_DOS_SIGNATURE && d->e_lfanew > 0
             && (DWORD) d->e_lfanew + sizeof(IMAGE_NT_HEADERS) <= mbi.RegionSize) {
            const IMAGE_NT_HEADERS *nt = (const IMAGE_NT_HEADERS *) (base + d->e_lfanew);
            if (nt->Signature == IMAGE_NT_SIGNATURE)
               size = nt->OptionalHeader.SizeOfImage;
         }
         mod[0] = '\0';
         GetModuleFileNameA((HMODULE) base, mod, sizeof(mod));
         fprintf(f, "# mod %08lx %08lx %s\n", (unsigned long) base, (unsigned long) size,
                 mod[0] ? mod : "?");
         last = base;
      }
      next = (DWORD) mbi.BaseAddress + (DWORD) mbi.RegionSize;
      if (next <= a)
         break;
      a = next;
   }
}

/* <path>.stk, little-endian DWORDs: "RGLSTK1" + NUL, then rec_dwords,
 * records, frames, chain depth, raw words, dropped, 0, 0; then one length
 * in microseconds per frame (frame i runs from swap i to swap i + 1; frame 0
 * from the start of sampling); then the records. */
static void
stk_write(FILE *t)
{
   char path[MAX_PATH + 8];
   FILE *f;
   DWORD h[8], nrec = prof_stk_n, nfr = (DWORD) prof_seq;
   if (nfr > PROF_STK_FRAMES)
      nfr = PROF_STK_FRAMES;
   stk_modules(t);
   _snprintf(path, sizeof(path), "%s.stk", prof_path);
   path[sizeof(path) - 1] = '\0';
   fprintf(t, "# stk %s records=%lu frames=%lu dropped=%lu chain=%u raw=%u\n", path,
           (unsigned long) nrec, (unsigned long) nfr, (unsigned long) prof_stk_dropped,
           PROF_CHAIN, PROF_RAW);
   f = fopen(path, "wb");
   if (!f) {
      rgl_log("fxprof: cannot write %s", path);
      return;
   }
   h[0] = (DWORD) (sizeof(prof_rec) / sizeof(DWORD));
   h[1] = nrec; h[2] = nfr; h[3] = PROF_CHAIN; h[4] = PROF_RAW;
   h[5] = prof_stk_dropped; h[6] = 0; h[7] = 0;
   if (fwrite("RGLSTK1", 1, 8, f) != 8 || fwrite(h, sizeof(h), 1, f) != 1
       || (nfr && fwrite(prof_fdur, sizeof(DWORD), nfr, f) != nfr)
       || (nrec && fwrite(prof_stk, sizeof(prof_rec), nrec, f) != nrec))
      rgl_log("fxprof: short write %s", path);
   fclose(f);
   rgl_log("fxprof: wrote %lu stack records, %lu frame lengths -> %s",
           (unsigned long) nrec, (unsigned long) nfr, path);
}

void
fxProfStart(void)
{
   const char *p;
   DWORD tid;
   if (prof_thread || !(p = getenv("RETROGL_PROF")) || !*p)
      return;
   lstrcpynA(prof_path, p, sizeof(prof_path));
   if (!DuplicateHandle(GetCurrentProcess(), GetCurrentThread(), GetCurrentProcess(),
                        &prof_target, THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT |
                        THREAD_QUERY_INFORMATION, FALSE, 0)) {
      rgl_log("fxprof: DuplicateHandle failed (%lu) - no profile", GetLastError());
      return;
   }
   {  /* 1 ms Sleep needs the 1 ms timer; most id engines already set it */
      HMODULE w = LoadLibraryA("winmm.dll");
      FARPROC f = w ? GetProcAddress(w, "timeBeginPeriod") : NULL;
      if (f) ((UINT (WINAPI *)(UINT)) f)(1);
   }
   prof_lastswap = GetTickCount() - 1000;
   {  /* [retro3dfx 0.1.101 candidate] RETROGL_PROF_FRAME */
      const char *fr = getenv("RETROGL_PROF_FRAME");
      long ms = fr ? strtol(fr, NULL, 10) : 0;
      if (ms > 0 && ms <= 1000 && QueryPerformanceFrequency(&prof_qpf)
          && prof_qpf.QuadPart > 0) {
         QueryPerformanceCounter(&prof_prev);
         prof_frame_ms = (DWORD) ms;
      }
   }
   {  /* [retro3dfx 0.1.100-stkprof candidate] RETROGL_PROF_STACK */
      const char *st = getenv("RETROGL_PROF_STACK");
      if (st && *st && *st != '0') {
         if (!prof_qpf.QuadPart && QueryPerformanceFrequency(&prof_qpf)
             && prof_qpf.QuadPart > 0)
            QueryPerformanceCounter(&prof_prev);
         if (prof_qpf.QuadPart > 0) {
            prof_stk = (prof_rec *) VirtualAlloc(NULL, PROF_STK_RECS * sizeof(prof_rec),
                                                 MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            prof_fdur = (DWORD *) VirtualAlloc(NULL, PROF_STK_FRAMES * sizeof(DWORD),
                                               MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
         }
         if (!prof_stk || !prof_fdur) {
            if (prof_stk) VirtualFree(prof_stk, 0, MEM_RELEASE);
            if (prof_fdur) VirtualFree(prof_fdur, 0, MEM_RELEASE);
            prof_stk = NULL;
            prof_fdur = NULL;
            rgl_log("fxprof: RETROGL_PROF_STACK - no buffers (%lu) - no stacks",
                    GetLastError());
         } else {
            prof_tib = (volatile NT_TIB *) NtCurrentTeb();
         }
      }
   }
   prof_run = 1;
   prof_thread = CreateThread(NULL, 0, prof_main, NULL, 0, &tid);
   if (!prof_thread) {
      prof_run = 0;
      rgl_log("fxprof: CreateThread failed (%lu) - no profile", GetLastError());
      return;
   }
   SetThreadPriority(prof_thread, THREAD_PRIORITY_TIME_CRITICAL);
   rgl_log("fxprof: sampling render thread %lu -> %s (%s%s)",
           (unsigned long) GetCurrentThreadId(), prof_path,
           prof_frame_ms ? "frames up to RETROGL_PROF_FRAME ms" : "a swap in the last 100 ms",
           prof_stk ? "; stacks and frame lengths -> <path>.stk" : "");
}

void
fxProfFrame(void)
{
   prof_lastswap = GetTickCount();
   /* both 0 unless RETROGL_PROF and RETROGL_PROF_FRAME / RETROGL_PROF_STACK are set */
   if (prof_frame_ms || prof_fdur) {
      LARGE_INTEGER now;
      LONG s = prof_seq;
      LONGLONG d;
      QueryPerformanceCounter(&now);
      d = now.QuadPart - prof_prev.QuadPart;
      if (prof_frame_ms) {
         LONGLONG ms = (d * 1000) / prof_qpf.QuadPart;
         prof_dur[(DWORD) s & (PROF_DURS - 1)] = ms > 0xFFFFFFF ? 0xFFFFFFFu : (DWORD) ms;
      }
      if (prof_fdur && (DWORD) s < PROF_STK_FRAMES) {
         LONGLONG us = (d * 1000000) / prof_qpf.QuadPart;
         prof_fdur[s] = us > 0xFFFFFFFF ? 0xFFFFFFFFu : (DWORD) us;
      }
      prof_prev = now;
      InterlockedIncrement((LONG *) &prof_seq);   /* publishes the lengths above */
   }
}

void
fxProfStop(void)
{
   FILE *f;
   DWORD k, n = 0;
   if (!prof_thread)
      return;
   prof_run = 0;
   WaitForSingleObject(prof_thread, 500);
   CloseHandle(prof_thread);
   prof_thread = NULL;
   f = fopen(prof_path, "w");
   if (!f) {
      rgl_log("fxprof: cannot write %s", prof_path);
      return;
   }
   fprintf(f, "# retrogl fxprof v1 samples=%lu idle=%lu dropped=%lu frame_ms=%lu"
              " frames_kept=%lu frames_long=%lu\n",
           (unsigned long) prof_samples, (unsigned long) prof_idle,
           (unsigned long) prof_dropped, (unsigned long) prof_frame_ms,
           (unsigned long) prof_frames_kept, (unsigned long) prof_frames_long);
   for (k = 0; k < PROF_SLOTS; k++) {
      MEMORY_BASIC_INFORMATION mbi;
      char mod[MAX_PATH];
      if (!prof_eip[k])
         continue;
      mod[0] = '\0';
      if (VirtualQuery((LPCVOID) prof_eip[k], &mbi, sizeof(mbi)) && mbi.AllocationBase)
         GetModuleFileNameA((HMODULE) mbi.AllocationBase, mod, sizeof(mod));
      else
         mbi.AllocationBase = NULL;
      fprintf(f, "%08lx %lu %08lx %s\n", (unsigned long) prof_eip[k],
              (unsigned long) prof_cnt[k], (unsigned long) mbi.AllocationBase,
              mod[0] ? mod : "?");
      n++;
   }
   if (prof_stk)
      stk_write(f);
   fclose(f);
   rgl_log("fxprof: wrote %lu addresses, %lu samples -> %s",
           (unsigned long) n, (unsigned long) prof_samples, prof_path);
}
