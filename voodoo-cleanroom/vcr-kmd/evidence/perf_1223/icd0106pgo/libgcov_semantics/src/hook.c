/* the dump hook as fxpgo.c will carry it (test copy) */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
extern void __gcov_dump(void);
extern void __gcov_reset(void);
static long every;
static unsigned long swaps, dumps;
static void logf_(const char *what)
{
   FILE *f = fopen("C:\\hooklog.txt", "a");
   if (f) { fprintf(f, "%s swaps=%lu dumps=%lu\n", what, swaps, dumps); fclose(f); }
}
__declspec(dllexport) void __stdcall t_swap(void)
{
   if (!every) {
      const char *e = getenv("T_EVERY");
      long v = e ? atol(e) : 0;
      every = v > 0 ? v : 600;
   }
   if (++swaps % every == 0) {
      __gcov_dump();
      __gcov_reset();
      dumps++;
      logf_("periodic dump+reset");
   }
}
static void __attribute__((destructor)) t_fini(void)
{
   logf_("destructor (DLL_PROCESS_DETACH): dump");
   __gcov_dump();
}
