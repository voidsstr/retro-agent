/* reviewer harness, loader half: LoadLibrary the ICD, call the function at <rva> */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
int run2(void *fn, int mode);
int main(int argc, char **argv)
{
   HMODULE h = LoadLibraryA(argv[1]);
   if (!h) { fprintf(stderr, "LoadLibrary %s failed %lu\n", argv[1], GetLastError()); return 2; }
   return run2((char *) h + strtoul(argv[2], NULL, 16), atoi(argv[3]));
}
