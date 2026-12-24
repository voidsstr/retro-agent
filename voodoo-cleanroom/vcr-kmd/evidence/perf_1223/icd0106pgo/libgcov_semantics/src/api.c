#include <windows.h>
#include <stdio.h>
int work(int n);
__declspec(dllexport) int __stdcall t_work(int n) { return work(n); }
BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID res)
{
   (void)h;
   if (r == DLL_PROCESS_DETACH) {
      FILE *f = fopen("C:\\hooklog.txt", "a");
      if (f) { fprintf(f, "DllMain PROCESS_DETACH reserved=%p\n", res); fclose(f); }
   }
   return TRUE;
}
