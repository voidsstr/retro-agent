/* stktest.c - exercises the 0.1.100-stkprof candidate's RETROGL_PROF_STACK
 * (fxprof.c, fork branch retro3dfx-0100-stkprof) on Windows XP before it goes
 * near a game: a "render thread" with a known call chain and a known system
 * call, ten frames made long on purpose, then the profile is written exactly
 * as the ICD writes it at exit.
 *
 *   main -> level1 -> level2 -> spin_leaf        CPU work, no frame pointers (-O2)
 *   main -> sleeper -> Sleep(2)                  NtDelayExecution, from kernel32!SleepEx
 *   frames 300-309 also Sleep(150)               long frames: --frames max:100 drops them
 *
 * Build: i686-w64-mingw32-gcc -O2 -march=pentium3 -static-libgcc -o stktest.exe stktest.c \
 *          fxprof.c -I<fork>/src/mesa/drivers/glide
 * Run:   RETROGL_PROF=<dir>\prof.txt RETROGL_PROF_STACK=1 RETROGL_PROF_FRAME=100 stktest.exe
 */
#include <windows.h>
#include <stdio.h>

void fxProfStart(void);
void fxProfFrame(void);
void fxProfStop(void);

static volatile DWORD sink;

__attribute__((noinline)) static void spin_leaf(int n)
{
   int i;
   for (i = 0; i < n; i++)
      sink += (DWORD) i * 7u;
}

__attribute__((noinline)) static void level2(int n) { spin_leaf(n); sink++; }
__attribute__((noinline)) static void level1(int n) { level2(n); sink++; }
__attribute__((noinline)) static void sleeper(void) { Sleep(2); sink++; }

int main(void)
{
   int f;
   fxProfStart();
   for (f = 0; f < 600; f++) {
      level1(3000000);
      sleeper();
      if (f >= 300 && f < 310)
         Sleep(150);
      fxProfFrame();
   }
   fxProfStop();
   printf("stktest: 600 frames done, sink %lu\n", (unsigned long) sink);
   return 0;
}
