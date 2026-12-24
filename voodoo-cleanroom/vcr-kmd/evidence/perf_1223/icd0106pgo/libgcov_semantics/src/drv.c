/* not instrumented: loads the DLL and drives it; argv: <works before> <swaps> <works after> <free|exit|term> */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
typedef int (__stdcall *workfn)(int);
typedef void (__stdcall *swapfn)(void);
int main(int argc, char **argv)
{
   HMODULE h = LoadLibraryA("pgot.dll");
   workfn w; swapfn s; int i, a, n, b;
   if (!h || argc < 5) { printf("load failed or usage\n"); return 2; }
   w = (workfn) GetProcAddress(h, "t_work@4"); if (!w) w = (workfn) GetProcAddress(h, "t_work");
   s = (swapfn) GetProcAddress(h, "t_swap@0"); if (!s) s = (swapfn) GetProcAddress(h, "t_swap");
   if (!w || !s) { printf("no exports\n"); return 3; }
   a = atoi(argv[1]); n = atoi(argv[2]); b = atoi(argv[3]);
   for (i = 0; i < a; i++) w(100);
   for (i = 0; i < n; i++) s();
   for (i = 0; i < b; i++) w(100);
   printf("drv: %d work, %d swaps, %d work, then %s\n", a, n, b, argv[4]); fflush(stdout);
   if (!strcmp(argv[4], "free")) { FreeLibrary(h); ExitProcess(0); }
   if (!strcmp(argv[4], "term")) TerminateProcess(GetCurrentProcess(), 7);
   ExitProcess(0);
   return 0;
}
