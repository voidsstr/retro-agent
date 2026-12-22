/* vstarget.c - a target of known shape for vcrsamp's own checks under Wine
 * and in the XP build VM (../README.md, "Evidence"). Built by `make target`.
 *
 *   vstarget.exe <secs> [spin|wait|deep|idle]
 *
 * spin  main -> level1 -> level2 -> spin_leaf burns the main thread, and a
 *       decoy thread burns about a tenth of a CPU (1 ms busy in decoy_leaf,
 *       9 ms asleep): vcrsamp's "busiest" must choose main, attribute most
 *       samples to spin_leaf and walk the EBP chain back to main;
 *       `--thread <decoy tid>` must see decoy_leaf.
 * wait  as spin, but level2 calls wait_leaf, which blocks in
 *       WaitForSingleObject: a thread inside a system call.
 * deep  level2 recurses 60 frames (deep) before spin_leaf: a chain deeper
 *       than vcrsamp's --chain.
 * idle  every thread sleeps: vcrsamp's "busiest" must refuse.
 *
 * At its start it writes vstarget.txt beside itself (pid=, main_tid=,
 * decoy_tid=); every second the main thread appends `t=<s> iter=<n>` to
 * vstarget.log, so a run with vcrsamp attached can be set against one without
 * (the sampler's cost to the target). It exits after <secs>.
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NOI __attribute__((noinline, noclone))

static char g_dir[MAX_PATH];
static volatile unsigned g_sink;
static volatile LONG g_stop;
static DWORD g_end;
static FILE *g_log;
static HANDLE g_never;                 /* an event nobody sets: wait_leaf's wait */

NOI static unsigned spin_leaf(unsigned x)
{
   int i;
   for (i = 0; i < 200000; i++)
      x = x * 1103515245u + 12345u;    /* ~0.2-0.5 ms: the samples land here */
   return x;
}

NOI static unsigned wait_leaf(unsigned x)
{
   WaitForSingleObject(g_never, 20);  /* the thread sits in a system call */
   return x + 1u;
}

NOI static unsigned deep(int n, unsigned x)
{
   if (n > 0)
      x = deep(n - 1, x ^ (unsigned) n) + 1u;  /* not a tail call */
   else
      x = spin_leaf(x);
   return x;
}

NOI static unsigned level2(const char *mode)
{
   unsigned x = 1, iter = 0, last_s = 0;
   DWORD t0 = GetTickCount();
   int w = !strcmp(mode, "wait"), d = !strcmp(mode, "deep");
   for (;;) {
      DWORD now = GetTickCount();
      if ((LONG) (now - g_end) >= 0)
         break;
      x = w ? wait_leaf(x) : d ? deep(60, x) : spin_leaf(x);
      iter++;
      if ((now - t0) / 1000u != last_s) {
         last_s = (now - t0) / 1000u;
         fprintf(g_log, "t=%u iter=%u\n", last_s, iter);
         fflush(g_log);
         iter = 0;
      }
   }
   return x;
}

NOI static unsigned level1(const char *mode)
{
   return level2(mode) + 1u;
}

NOI static void decoy_leaf(void)
{
   LARGE_INTEGER f, a, b;
   QueryPerformanceFrequency(&f);
   QueryPerformanceCounter(&a);
   do {
      g_sink = g_sink * 69069u + 1u;
      QueryPerformanceCounter(&b);
   } while ((b.QuadPart - a.QuadPart) * 1000 < f.QuadPart);   /* 1 ms */
}

NOI static DWORD WINAPI decoy_main(LPVOID idle)
{
   while (!g_stop) {
      if (idle) {                     /* idle: one wake a second, no CPU to speak of */
         WaitForSingleObject(g_never, 1000);
         continue;
      }
      decoy_leaf();
      Sleep(9);
   }
   return 0;
}

int main(int argc, char **argv)
{
   char path[MAX_PATH + 32], *slash;
   const char *mode = argc > 2 ? argv[2] : "spin";
   int secs = argc > 1 ? atoi(argv[1]) : 30, idle = !strcmp(mode, "idle");
   DWORD decoy_tid = 0;
   HANDLE decoy;
   FILE *f;
   if (secs <= 0 || (strcmp(mode, "spin") && strcmp(mode, "wait") && strcmp(mode, "deep") && !idle)) {
      fprintf(stderr, "usage: vstarget <secs> [spin|wait|deep|idle]\n");
      return 2;
   }
   GetModuleFileNameA(NULL, g_dir, sizeof(g_dir));
   slash = strrchr(g_dir, '\\');
   if (slash)
      slash[1] = '\0';
   else
      g_dir[0] = '\0';
   g_never = CreateEventA(NULL, TRUE, FALSE, NULL);
   g_end = GetTickCount() + (DWORD) secs * 1000u;
   decoy = CreateThread(NULL, 0, decoy_main, (LPVOID) (INT_PTR) idle, 0, &decoy_tid);
   snprintf(path, sizeof(path), "%svstarget.log", g_dir);
   g_log = fopen(path, "w");
   if (!g_log)
      return 3;
   snprintf(path, sizeof(path), "%svstarget.txt", g_dir);
   f = fopen(path, "w");
   if (!f)
      return 3;
   fprintf(f, "pid=%lu main_tid=%lu decoy_tid=%lu mode=%s secs=%d\n", GetCurrentProcessId(),
           GetCurrentThreadId(), decoy_tid, mode, secs);
   fclose(f);
   if (idle) {                        /* blocked the whole run: no CPU at all */
      WaitForSingleObject(g_never, (DWORD) secs * 1000u);
   } else {
      g_sink = level1(mode);
   }
   g_stop = 1;
   WaitForSingleObject(decoy, 2000);
   fprintf(g_log, "end\n");
   fclose(g_log);
   return 0;
}
